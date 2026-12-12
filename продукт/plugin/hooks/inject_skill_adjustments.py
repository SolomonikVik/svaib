#!/usr/bin/env python3
"""
Надстройки скиллов: правила компании и папки к применённому скиллу.

    inject_skill_adjustments.py post     # PostToolUse: Skill, чтение SKILL.md, обращение к файлам пространства
    inject_skill_adjustments.py prompt   # UserPromptSubmit: `/плагин:скилл` Claude, `$скилл` Codex, `/skill:скилл` Pi
    inject_skill_adjustments.py compact  # SessionStart compact|clear, PostCompact: отметки подачи снимаются

Применение скилла делает его текущим в сессии и подаёт надстройку компании
`.svaib/skill-adjustments/<скилл>.md` и надстройки `<папка>/.skill-adjustments/<скилл>.md` папок,
к которым сессия уже обращалась, с их родителями. Обращение к файлу при текущем скилле подаёт
надстройки папки файла и её родителей. Каждая надстройка подаётся один раз до сжатия разговора,
весь ответ события — не длиннее LIMIT
знаков: не поместилось — начало по целым абзацам и ссылка на файл с полным текстом. Хост не сообщает конец работы скилла: текущим он остаётся
до следующего применения. У субагента свои отметки — ключ `session_id` + `agent_id`.

Применение — только фактическое: инструмент Skill, чтение `skills/<имя>/SKILL.md` инструментом Read
или командой чтения, явный вызов известного скилла в синтаксисе своего хоста. Путь в `echo`, чужая
команда, `$слово` вне Codex — не применение. Вне пространства svaib обработчик молчит. Сбой — лог и код 0.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import hook_paths   # разбор обращений — библиотека хуков (спецификация хука, §5.5)
    import hook_space
    SHELL_TOOLS = ("Bash", "PowerShell", *hook_paths.SHELL_TOOLS)
except ImportError:     # неполная поставка: сбой ловит main, сессия не падает
    hook_paths = hook_space = None
    SHELL_TOOLS = ()

COMPANY = os.path.join(".svaib", "skill-adjustments")
FOLDER = ".skill-adjustments"
LIMIT = 600               # знаков на весь ответ хука, вместе с пометкой и ссылкой
LINK_LIMIT = 320          # знаков на путь к файлу полного текста: ссылка не съедает лимит
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
SID_RE = re.compile(r"[^A-Za-z0-9_.-]")
CLAUDE_COMMAND = re.compile(r"\s*/(?:([a-z0-9][\w.-]*):)?([a-z0-9][a-z0-9-]*)(?=\s|$)")
PI_COMMAND = re.compile(r"/skill:([a-z0-9][a-z0-9-]*)(?= |\Z)")      # как разбирает Pi: имя до пробела
CODEX_MENTION = re.compile(r"(?<![\w$])\$(?:([a-z0-9][\w.-]*):)?([a-z][a-z0-9-]*)(?![\w-])")   # имя — весь токен
READ_COMMANDS = frozenset({"cat", "head", "tail", "sed", "less", "more", "awk", "nl", "bat",
                           "get-content", "gc", "type"})
TOUCHED_MAX = 200         # папок с надстройками в памяти сессии


# ---------------------------------------------------------------------------- хост, корень, ключ

def detect_host(hook_input: dict, host: str) -> str:
    if host != "auto":
        return host
    locator = os.path.basename(str(hook_input.get("transcript_path") or ""))
    return "codex" if hook_input.get("turn_id") or locator.startswith("rollout") else "claude"


def node_key(hook_input: dict) -> str:
    sid = SID_RE.sub("_", hook_input.get("session_id") or "")[:80]
    agent = SID_RE.sub("_", hook_input.get("agent_id") or "")[:40]
    return f"{sid}.{agent}" if agent and sid else sid


# ---------------------------------------------------------------------------- состояние сессии

def _path(key: str, suffix: str) -> str:
    return os.path.join(hook_space.state_dir(), "sessions", f"{key}.adjust.{suffix}")


def _write(p: str, text: str) -> None:
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}"
    try:
        os.remove(tmp)                               # остаток прошлого процесса — со своими правами
    except FileNotFoundError:
        pass
    # 0600 с момента создания: в файле может быть текст надстроек, закрытых от остальных
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, p)


def current_skill(key: str) -> str | None:
    try:
        with open(_path(key, "skill"), encoding="utf-8") as f:
            name = f.read().strip()
    except OSError:
        return None
    return name if NAME.fullmatch(name) else None


def set_current(key: str, skill: str) -> None:
    _write(_path(key, "skill"), skill)


def touched(key: str, root: str) -> list[str]:
    """Папки пространства `root` с надстройками, к которым сессия уже обращалась."""
    d = _path(key, "touched")
    try:
        lines = [read_text(os.path.join(d, n)) for n in sorted(os.listdir(d)) if len(n) == 16]
    except OSError:
        return []
    folders = []
    for line in lines:
        try:
            rel = os.path.relpath(line, root)
        except ValueError:
            continue
        if line and not rel.startswith(".."):
            folders.extend(folders_of(root, line))
    return list(dict.fromkeys(folders))


def touch(key: str, root: str, targets: list[str]) -> None:
    """Запомнить папки с надстройками, к которым обратился вызов: скилл, применённый позже, получит
    и их. Пишется до проверки текущего скилла — параллельное применение не теряет это чтение.
    Каждая папка — свой файл: параллельные вызовы не перезаписывают друг друга."""
    found = [os.path.join(root, f) for f in folders_with_adjustments(root, targets)]
    if not found:
        return
    d = _path(key, "touched")
    if os.path.isfile(d):                            # прежний формат — один файл
        os.remove(d)
    os.makedirs(d, exist_ok=True)
    if len(os.listdir(d)) >= TOUCHED_MAX:
        return
    for folder in found:
        p = os.path.join(d, hashlib.sha1(os.path.normcase(folder).encode("utf-8")).hexdigest()[:16])
        if not os.path.exists(p):
            _write(p, folder)


def mark(key: str, root: str, skill: str, rel: str) -> bool:
    """Атомарно: True — подаём мы, False — уже подано в этой сессии для этого пространства."""
    ident = "\0".join((os.path.normcase(os.path.abspath(root)), skill, os.path.normcase(rel)))
    p = _path(key, f"sent.{hashlib.sha1(ident.encode('utf-8')).hexdigest()[:16]}")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    try:
        os.close(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    except FileExistsError:
        return False
    return True


def clear(session_id: str, *, everything: bool = False) -> None:
    """После сжатия надстройки ушли из контекста — пустить снова. `everything` — смена ветки Pi:
    забыть и текущий скилл, и папки."""
    sid = SID_RE.sub("_", session_id or "")[:80]
    if not sid:
        return
    d = os.path.join(hook_space.state_dir(), "sessions")
    kind = ".adjust." if everything else ".adjust.sent."
    try:
        for name in os.listdir(d):
            if name.startswith(f"{sid}.") and kind in name:
                p = os.path.join(d, name)
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    except OSError:
        pass


# ---------------------------------------------------------------------------- какой скилл применён

def skill_of_file(path: str) -> str | None:
    """`…/skills/<имя>/SKILL.md` — существующий файл; регистр букв не важен (Windows)."""
    parts = [p for p in re.split(r"[\\/]+", path) if p]
    if len(parts) < 3 or parts[-1].lower() != "skill.md" or parts[-3].lower() != "skills":
        return None
    name = parts[-2].lower()
    return name if NAME.fullmatch(name) and os.path.isfile(path) else None


def plugin_root() -> str:
    return os.environ.get("CLAUDE_PLUGIN_ROOT") or os.environ.get("PLUGIN_ROOT") \
        or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def plugin_name() -> str:
    for rel in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
        try:
            with open(os.path.join(plugin_root(), rel), encoding="utf-8") as f:
                return str(json.load(f).get("name") or "")
        except (OSError, ValueError, AttributeError):
            continue
    return "svaib"


def known_skill(name: str, root: str, host: str, prefix: str | None = None) -> bool:
    """Скилл есть там, откуда его загружает этот хост: скилл чужого хоста хост не загрузит, и
    надстройка пришла бы без тела. С префиксом — только в плагине с этим именем."""
    home = os.path.expanduser("~")
    config = {"claude": os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude"),
              "codex": os.environ.get("CODEX_HOME") or os.path.join(home, ".codex"),
              "pi": os.environ.get("PI_CODING_AGENT_DIR") or os.path.join(home, ".pi", "agent")}[host]
    if prefix:
        places = [os.path.join(plugin_root(), "skills")] if prefix == plugin_name() else []
        if host != "pi":
            cache = os.path.join(config, "plugins", "cache")
            places += glob.glob(os.path.join(glob.escape(cache), "*", glob.escape(prefix), "*", "skills"))
    else:
        local = {"claude": [".claude"], "codex": [".agents"], "pi": [".pi", ".agents"]}[host]
        # Codex зовёт скилл плагина только с префиксом `$svaib:имя`: голое имя его не откроет.
        places = [os.path.join(config, "skills")]
        if host != "codex":
            places.append(os.path.join(plugin_root(), "skills"))
        places += [os.path.join(root, d, "skills") for d in local]
        if host != "claude":
            places.append(os.path.join(home, ".agents", "skills"))
    return any(os.path.isfile(os.path.join(p, name, "SKILL.md")) for p in places)


def failed(hook_input: dict) -> bool:
    r = hook_input.get("tool_response")
    if isinstance(r, dict):
        code = r.get("exit_code", r.get("exitCode"))
        return bool(r.get("is_error") or r.get("isError") or r.get("interrupted")
                    or r.get("success") is False or (isinstance(code, int) and code != 0))
    if isinstance(r, str):
        m = re.match(r"\s*exit[ _]code\s*[:=]\s*(-?\d+)", r, re.I)
        return bool(m and m.group(1) != "0")
    return False


def output_of(hook_input: dict) -> str | None:
    """Вывод команды оболочки, если хост его передал."""
    r = hook_input.get("tool_response")
    if isinstance(r, dict):
        r = next((r[k] for k in ("output", "stdout", "aggregated_output") if isinstance(r.get(k), str)), None)
    return r if isinstance(r, str) else None


def shows(output: str | None, path: str) -> bool:
    """В выводе есть строка файла. Codex не передаёт код выхода: упавший `cat` отличает только вывод."""
    if output is None:
        return True
    lines = [line.strip() for line in (read_text(path) or "").splitlines()]
    return any(len(line) >= 8 and line in output for line in lines)


def read_files(hook_input: dict) -> list[str]:
    """Файлы, которые вызов прочитал: Read и аргументы команд чтения; скилл может лежать вне пространства."""
    tool, ti = hook_input.get("tool_name") or "", hook_input.get("tool_input")
    if not isinstance(ti, dict):
        return []
    cwd = hook_input.get("cwd") or os.getcwd()
    if tool == "Read":
        p = ti.get("file_path")
        return [os.path.abspath(os.path.join(cwd, os.path.expanduser(p)))] if isinstance(p, str) and p else []
    if tool in SHELL_TOOLS:
        anchor = os.path.splitdrive(os.path.abspath(cwd))[0] + os.sep     # граница — весь диск
        return hook_paths.bash_paths(hook_paths.shell_text(ti), cwd, anchor,
                                     powershell=hook_paths.powershell_input(ti, tool), commands=READ_COMMANDS)
    return []


def applied_by_tool(hook_input: dict) -> str | None:
    """Скилл, применённый этим вызовом: инструмент Skill или прочитанный `skills/<имя>/SKILL.md`."""
    tool, ti = hook_input.get("tool_name") or "", hook_input.get("tool_input")
    if not isinstance(ti, dict) or failed(hook_input):
        return None
    if tool == "Skill":
        name = str(ti.get("skill") or "").split(":")[-1]
        return name if NAME.fullmatch(name) else None
    output = output_of(hook_input) if tool != "Read" else None
    found = [s for p in read_files(hook_input) if (s := skill_of_file(p)) and shows(output, p)]
    return found[-1] if found else None


def applied_by_prompt(prompt: str, root: str, host: str) -> list[str]:
    """Скиллы явного вызова в синтаксисе своего хоста, по порядку."""
    if host == "pi":
        m = PI_COMMAND.match(prompt)
        return [m.group(1)] if m and known_skill(m.group(1), root, host) else []
    if host == "codex":
        found = [n for p, n in CODEX_MENTION.findall(prompt) if known_skill(n, root, host, p or None)]
        return list(dict.fromkeys(found))
    m = CLAUDE_COMMAND.match(prompt)
    return [m.group(2)] if m and known_skill(m.group(2), root, host, m.group(1)) else []


# ---------------------------------------------------------------------------- тексты надстроек

def read_text(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip() or None
    except (OSError, UnicodeError):
        return None


def folders_of(root: str, target: str) -> list[str]:
    """Папки от верхней к папке цели, без корня. Цель внутри служебной папки с точкой — не работа
    в папке: так агент читает саму надстройку, скилл или `.svaib/`."""
    base = target if os.path.isdir(target) else os.path.dirname(target)
    try:
        rel = os.path.relpath(base, root)
    except ValueError:
        return []
    parts = rel.split(os.sep)
    if rel == "." or rel.startswith("..") or any(seg.startswith(".") for seg in parts):
        return []
    return [os.path.join(*parts[:i]) for i in range(1, len(parts) + 1)]


def folders_with_adjustments(root: str, targets: list[str]) -> list[str]:
    return [f for f in dict.fromkeys(f for t in targets for f in folders_of(root, t))
            if os.path.isdir(os.path.join(root, f, FOLDER))]


def candidates(root: str, skill: str, folders: list[str]) -> list[tuple[str, str]]:
    """(относительный путь, заголовок) существующих надстроек: компания, затем папки сверху вниз."""
    out = [(os.path.join(COMPANY, f"{skill}.md"), f"## Надстройка компании к скиллу `{skill}`")]
    for folder in sorted(dict.fromkeys(folders), key=lambda f: f.count(os.sep)):
        out.append((os.path.join(folder, FOLDER, f"{skill}.md"),
                    f"## Надстройка папки `{folder.replace(os.sep, '/')}/` к скиллу `{skill}`"))
    return [(rel, head) for rel, head in out if os.path.isfile(os.path.join(root, rel))]


def short_dir(base: str) -> str:
    """Своя папка пользователя во временном каталоге — для пути, который иначе не помещается в ответ.
    Папку, созданную не нами или открытую другим, не берём."""
    d = os.path.join(base, f"svaib-adjust-{os.getuid()}" if hasattr(os, "getuid") else "svaib-adjust")
    os.makedirs(d, mode=0o700, exist_ok=True)
    info = os.lstat(d)
    if not stat.S_ISDIR(info.st_mode) or (hasattr(os, "getuid") and (info.st_uid != os.getuid() or info.st_mode & 0o077)):
        raise OSError(f"чужая временная папка: {d}")
    return d


def full_file(key: str, text: str, hook_input: dict, host: str) -> str | None:
    """Полный текст надстроек события — в файл, который агент откроет в той же сессии. Claude Code
    без запроса читает только проект и свою папку сессии: файл — рядом с журналом сессии. Codex и Pi
    читают и папку состояния хуков. Путь длиннее LINK_LIMIT в ответ целиком не войдёт: тогда — папка
    состояния, а если и она длиннее — своя папка во временном каталоге."""
    digest = hashlib.sha1(text.encode('utf-8')).hexdigest()[:16]
    transcript = str(hook_input.get("transcript_path") or "")
    places = []
    if host == "claude" and transcript.endswith(".jsonl"):      # папка сессии уже своя у сессии и субагента
        places.append(os.path.join(transcript[:-len(".jsonl")], f"svaib.adjust.full.{digest}.md"))
    places.append(os.path.join(hook_space.state_dir(), "sessions", f"{key}.adjust.full.{digest}.md"))
    p = next((p for p in places if len(p) <= LINK_LIMIT), None)
    # Временный каталог; `TMPDIR` тоже бывает длинным — тогда системный /tmp.
    for base in dict.fromkeys([tempfile.gettempdir()] + (["/tmp"] if os.name != "nt" else [])):
        if p:
            break
        name = f"{key[:40]}.adjust.full.{digest}.md"
        if len(os.path.join(base, "svaib-adjust-00000", name)) + 10 > LINK_LIMIT:
            continue
        try:
            p = os.path.join(short_dir(base), name)
        except OSError:
            continue
    if not p:
        return None                                  # короткого места нет: ссылаемся на сами надстройки
    _write(p, text + "\n")
    return p


def fallback_note(rels: list[str], skills: list[str]) -> str:
    """Пометка без файла полного текста: адреса надстроек этого события в пространстве, в пределах LIMIT.
    Все файлы не помещаются — их папки (файл в папке назван именем скилла); не помещаются и папки —
    сколько войдёт и число остальных."""
    head = "\n\n… не поместилось. Полный текст — прочитай перед работой "
    files = head + "файлы надстроек: " + ", ".join(f"`{r}`" for r in rels) + "."
    if len(files) <= LIMIT:
        return files
    dirs = list(dict.fromkeys(r.rsplit("/", 1)[0] + "/" for r in rels))
    names = ", ".join(dict.fromkeys(skills))
    lead = head + f"надстройки к `{names}` в папках: " if len(names) < LIMIT // 3 else head + "надстройки скиллов события в папках: "
    shown = []
    for i, d in enumerate(dirs):
        rest = len(dirs) - i - 1
        tail = f" и ещё {rest}." if rest else "."
        if len(lead + ", ".join(f"`{x}`" for x in shown + [d]) + tail) > LIMIT:
            break
        shown.append(d)
    rest = len(dirs) - len(shown)
    return lead + ", ".join(f"`{x}`" for x in shown) + (f" и ещё {rest}." if rest else ".")


def assemble(hook_input: dict, host: str, key: str, root: str, skills: list[tuple[str, list[str]]]) -> str:
    """Неподанные надстройки скиллов события `(скилл, папки)` по порядку, не длиннее LIMIT."""
    blocks, rels = [], []
    for skill, folders in skills:
        for rel, head in candidates(root, skill, folders):
            text = read_text(os.path.join(root, rel))
            if text and mark(key, root, skill, rel):
                blocks.append(f"{head}\n\n{text}")
                rels.append(rel.replace(os.sep, "/"))
    full = "\n\n".join(blocks)
    if len(full) <= LIMIT:
        return full
    path = full_file(key, full, hook_input, host)
    if path:
        note = f"\n\n… не поместилось. Полный текст надстроек — прочитай перед работой: `{path}`"
    else:                                            # файлы надстроек в пространстве открываются всегда
        note = fallback_note(rels, [s for s, _ in skills])
    shown = []
    for para in full.split("\n\n"):
        if len("\n\n".join(shown + [para])) + len(note) > LIMIT:
            break
        shown.append(para)
    return ("\n\n".join(shown) + note).lstrip()


# ---------------------------------------------------------------------------- события

def context_for(mode: str, hook_input: dict, root: str, host: str) -> str:
    key = node_key(hook_input)
    if not key:
        return ""
    if mode == "prompt":
        skills = applied_by_prompt(str(hook_input.get("prompt") or ""), root, host)
        for s in skills:
            set_current(key, s)
        return assemble(hook_input, host, key, root, [(s, touched(key, root)) for s in skills])
    targets = hook_paths.targets_of(hook_input, root) if hook_input.get("tool_name") != "Skill" else []
    touch(key, root, targets)                        # до чтения текущего скилла: см. touch
    if mode == "touch":                              # Pi: чтение, пропущенное адаптером без текущего скилла
        return ""
    applied = applied_by_tool(hook_input)
    if applied:
        set_current(key, applied)
        return assemble(hook_input, host, key, root, [(applied, touched(key, root))])
    skill = current_skill(key)
    if not skill or not targets:
        return ""
    return assemble(hook_input, host, key, root, [(skill, folders_with_adjustments(root, targets))])


def run(mode: str, hook_input: dict, *, host: str = "auto") -> str:
    """Текст надстроек для события; пустая строка — подавать нечего."""
    if mode in ("compact", "reset"):
        clear(hook_input.get("session_id") or "", everything=mode == "reset")
        return ""
    host = detect_host(hook_input, host)
    root = hook_space.resolve_root(hook_input, use_claude_env=host == "claude")
    if not root:
        return ""
    text = context_for(mode, hook_input, root, host)
    if text:
        hook_paths.log("ok", stage="skill-adjustments", mode=mode, session_id=hook_input.get("session_id"),
                       tool=hook_input.get("tool_name"), chars=len(text))
    return text


def active(hook_input: dict) -> bool:
    """Есть ли у сессии текущий скилл: адаптер Pi без него не зовёт обработчик на каждое чтение."""
    key = node_key(hook_input)
    return bool(key and current_skill(key))


def main():
    mode = sys.argv[1].lower() if len(sys.argv) > 1 else "post"
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    try:
        raw = sys.stdin.read()
        hook_input = json.loads(raw) if raw.strip() else {}
        text = run(mode, hook_input, host=sys.argv[2] if len(sys.argv) > 2 else "auto")
        if text:
            event = hook_input.get("hook_event_name") or ("UserPromptSubmit" if mode == "prompt" else "PostToolUse")
            print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}},
                             ensure_ascii=False))
    except Exception as e:  # noqa: BLE001 — хук не имеет права уронить сессию
        if hook_paths:
            hook_paths.log("error", stage="skill-adjustments", mode=mode, error=f"{type(e).__name__}: {e}")
        print(f"inject_skill_adjustments: {type(e).__name__}: {e}", file=sys.stderr)
    sys.exit(0)


if __name__ == "__main__":
    main()
