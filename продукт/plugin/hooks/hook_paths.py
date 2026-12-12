"""
Разбор обращений инструментов: какие пути пространства затронул вызов Read/Glob/Grep или команда
оболочки Claude Code, Codex, Pi и Cowork. Библиотека без побочных действий при импорте: её берут
исполняемые хуки карты и надстроек скиллов (спецификация хука, §5.5).
"""
from __future__ import annotations

import datetime
import json
import os
import re

import hook_space


def log(outcome: str, **kv) -> None:
    """Общий лог хуков карты и надстроек: `space-map-hook.log` в каталоге состояния."""
    try:
        os.makedirs(hook_space.state_dir(), exist_ok=True)
        rec = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
               "outcome": outcome, **kv}
        with open(os.path.join(hook_space.state_dir(), "space-map-hook.log"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


GLOB_CHARS = set("*?[{")
ENTER_TOOLS = ("Read", "Glob", "Grep", "Bash")   # Bash — агент читает и через cat/ls/rg: карта и там
# Codex: типизированных Read/Glob/Grep у него нет — всё чтение идёт оболочкой.
# По документации хуков Codex исполнение шелла приходит как `tool_name: "Bash"` с командой
# в `tool_input.command`, то есть совместимо с Claude; но команда завёрнута в `/bin/bash -lc`,
# и без снятия обёртки путь не разбирается. Имена ниже — страховка на code-mode, где вызов
# приходит под своим именем; незнакомый инструмент пишется в лог и входом не считается.
SHELL_TOOLS = ("PowerShell", "exec", "shell", "local_shell", "unified_exec", "exec_command", "container.exec",
               "mcp__workspace__bash")   # Cowork «Only on this computer»: bash в VM — MCP-инструмент
SHELL_INPUT_KEYS = ("command", "cmd", "input", "script", "code")   # где лежит текст команды
# code-mode: команда лежит внутри JS-вызова — `await tools.exec_command({cmd:"sed …"})`
JS_EXEC_RE = re.compile(r"""exec_command\s*\(\s*\{[^{}]*?(?:cmd|command)\s*:\s*(["'`])((?:\\.|(?!\1).)*?)\1""",
                        re.S)
BASH_LIST_CMDS = {"cat", "head", "tail", "sed", "less", "more", "ls", "find", "tree", "grep", "rg", "awk", "wc", "stat", "file", "cd"}
BASH_PATTERN_CMDS = {"grep", "rg"}   # первый не-флаг — паттерн, не путь


def _literal_lead(pattern: str) -> str:
    lead = []
    for seg in str(pattern or "").replace("\\", "/").split("/"):
        if GLOB_CHARS & set(seg):
            break
        lead.append(seg)
    return "/".join(lead)


def powershell_input(ti: dict, tool: str = "") -> bool:
    """Явная оболочка/обёртка, затем буквальный синтаксис и имя инструмента.

    Codex может назвать PowerShell-команду Bash и не передать shell: один этот
    ярлык не определяет диалект. Значения аргументов и подстановки не исполняются.
    """
    shell = str(ti.get("shell") or "").replace("\\", "/").rsplit("/", 1)[-1].lower()
    text = next((ti[k] for k in SHELL_INPUT_KEYS if isinstance(ti.get(k), str)), "")
    executable = re.match(r'''^\s*(?:&\s*)?(?:"([^"]+)"|'([^']+)'|([^\s"']+))''', text)
    if executable:
        name = next(value for value in executable.groups() if value is not None)
        if name.replace("\\", "/").rsplit("/", 1)[-1].lower() in {"pwsh", "pwsh.exe", "powershell", "powershell.exe"}:
            return True
        if name.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe") in {"bash", "sh", "zsh", "dash"}:
            return False
    if shell in {"pwsh", "pwsh.exe", "powershell", "powershell.exe"}:
        return True
    if shell.removesuffix(".exe") in {"bash", "sh", "zsh", "dash"}:
        return False
    if tool == "PowerShell" or literal_powershell_command(text):
        return True
    return os.name == "nt" and tool not in {"Bash", "mcp__workspace__bash"} and not shell


class PowerShellToken(str):
    """Текст аргумента и его синтаксическая роль: строка ';' не оператор ;."""

    def __new__(cls, value: str, *, operator: bool = False, quoted: bool = False, start: int = -1):
        token = super().__new__(cls, value)
        token.operator, token.quoted = operator, quoted
        token.start = start
        return token


def ps_operator(token: str, values) -> bool:
    return getattr(token, "operator", False) and token in values


def powershell_tokens(text: str) -> list[PowerShellToken]:
    """Буквальные аргументы PowerShell; обратный слеш — часть пути, не escape Bash.

    Подстановки не вычисляются. Одинарные кавычки удваиваются, в двойных escape — backtick.
    Это сито путей, не исполнение и не полный парсер PowerShell.
    """
    out, token, quote, quoted, token_start, i = [], [], "", False, -1, 0
    def flush():
        nonlocal quoted, token_start
        if token or quoted:
            out.append(PowerShellToken("".join(token), quoted=quoted, start=token_start))
            token.clear()
        quoted = False
        token_start = -1
    while i < len(text):
        ch = text[i]
        if ch == "`" and quote != "'" and text[i + 1:i + 2] in {"\r", "\n"}:
            i += 2
            if text[i - 1] == "\r" and text[i:i + 1] == "\n":
                i += 1
            continue
        if quote:
            if ch == quote:
                if quote == "'" and text[i:i + 2] == "''":
                    token.append("'")
                    i += 2
                    continue
                quote = ""
            elif ch == "`" and quote == '"' and i + 1 < len(text):
                i += 1
                token.append(text[i])
            else:
                token.append(ch)
        elif ch in "'\"":
            if not token:
                quoted = True
                token_start = i
            quote = ch
        elif ch == "`" and i + 1 < len(text):
            if not token:
                token_start = i
            i += 1
            token.append(text[i])
        elif ch == "#" and not token:
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        elif ch.isspace():
            flush()
            if ch == "\n":
                out.append(PowerShellToken(";", operator=True, start=i))
        elif ch in ";|&<>,()":
            flush()
            if i + 1 < len(text) and text[i + 1] == ch and ch in "|&<>":
                out.append(PowerShellToken(ch * 2, operator=True, start=i))
                i += 1
            else:
                out.append(PowerShellToken(ch, operator=True, start=i))
        else:
            if not token:
                token_start = i
            token.append(ch)
        i += 1
    flush()
    return out


LITERAL_PS_COMMANDS = frozenset({
    "get-content", "get-childitem", "set-content", "add-content", "out-file",
    "copy-item", "move-item", "new-item", "clear-content", "rename-item", "tee-object",
    "set-location", "push-location", "pop-location", "write-output", "write-host",
})


def literal_powershell_command(text: str) -> bool:
    """Only a known, unquoted cmdlet at a command position disambiguates raw input.

    Ambiguous aliases (cp/mv/tee/cd), quoted values, dynamic subexpressions and
    Bash heredoc bodies cannot establish a PowerShell dialect.
    """
    tokens = powershell_tokens(text)
    if any(ps_operator(token, {"<<"}) for token in tokens):
        return False
    command, dynamic, previous, candidates = True, 0, None, set()
    for token in tokens:
        if dynamic:
            if ps_operator(token, {"("}):
                dynamic += 1
            elif ps_operator(token, {")"}):
                dynamic -= 1
            previous = token
            continue
        if ps_operator(token, {"("}):
            if previous is not None and not previous.quoted and previous in {"$", "@"}:
                dynamic = 1
                command = False
            else:
                command = True
        elif ps_operator(token, {";", "|", "||", "&&", "&"}):
            command = True
        elif ps_operator(token, {")"}):
            command = False
        elif command:
            if not token.operator and not token.quoted and token.lower() in LITERAL_PS_COMMANDS:
                candidates.add(token.lower())
            command = False
        previous = token
    if not candidates:
        return False
    # A Bash-escaped quote is not a PowerShell escape. Confirm command
    # positions in Bash's lexer too, so a cmdlet-looking word inside a real
    # Bash value cannot change its dialect. This does not interpret any input.
    import shlex
    lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    command = True
    try:
        for token in lexer:
            if token and set(token) <= set(";&|()\n"):
                command = True
            elif command:
                if token.lower() in candidates:
                    return True
                command = False
    except ValueError:
        # Backtick escaping can make valid PowerShell unparseable as Bash.
        return True
    return False


def powershell_literal_arrays(tokens: list[PowerShellToken]) -> list[PowerShellToken]:
    """Снять только скобки буквальных строковых массивов, без выполнения выражений."""
    out, i = [], 0
    while i < len(tokens):
        if ps_operator(tokens[i], {"("}):
            end = i + 1
            values, expect_value = [], True
            while end < len(tokens) and not ps_operator(tokens[end], {")"}):
                token = tokens[end]
                if expect_value and token.quoted and not token.operator:
                    values.append(token)
                elif not expect_value and ps_operator(token, {","}):
                    values.append(token)
                else:
                    break
                expect_value = not expect_value
                end += 1
            if end < len(tokens) and ps_operator(tokens[end], {")"}) and values and not expect_value:
                if out and out[-1] == "@" and not out[-1].quoted:
                    out.pop()
                out.extend(values)
                i = end + 1
                continue
        out.append(tokens[i])
        i += 1
    return out


def bash_paths(command: str, cwd: str, root: str, *, powershell: bool = False,
               commands: frozenset | None = None) -> list[str]:
    """Пути пространства в команде Bash: токены, которые существуют под корнем (файл или каталог);
    у токена с glob-символами — литеральное начало. Флаги и чужие пути отбрасываются; у grep/rg
    первый не-флаг — паттерн, не путь; голый токен без «/» (`ls clients`) считается путём только
    у команд чтения/листинга — `echo product` входом не является. Переменные и подстановки
    (`cat $FILE`, `$(pwd)/…`) не раскрываются: команда не выполняется. `commands` — брать пути
    только из аргументов этих команд (чтение `SKILL.md`, а не его упоминание в `echo`)."""
    import shlex
    try:
        toks = powershell_literal_arrays(powershell_tokens(command)) if powershell else shlex.split(command, posix=True)
    except ValueError:
        toks = command.split()
    out = []
    cmd = ""
    skip_pattern = False
    glued = False
    locations = []
    for t in toks:
        if glued:                               # прошлый токен кончался `;` — новая команда
            cmd, glued = "", False
        separator = ps_operator(t, {"|", "||", "&&", ";", "&", "(", ")"}) if powershell else t in ("|", "||", "&&", ";")
        if separator:
            cmd = ""
            continue
        if not powershell and t.endswith(";") and len(t) > 1:
            t, glued = t[:-1], True
        if not cmd and not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
            cmd = os.path.basename(t).lower() if powershell else os.path.basename(t)
            if powershell and cmd in {"pop-location", "popd"} and locations:
                cwd = locations.pop()
            skip_pattern = cmd in BASH_PATTERN_CMDS
            continue
        redirect = ps_operator(t, {">", ">>", "<"}) if powershell else t in (">", ">>", "<")
        if not t or t.startswith("-") or redirect:
            continue
        if cmd in ({"cd", "set-location", "sl", "chdir", "push-location", "pushd"} if powershell else {"cd"}):
            d = os.path.abspath(os.path.join(cwd, os.path.expanduser(t)))
            if os.path.isdir(d):
                if powershell and cmd in {"push-location", "pushd"}:
                    locations.append(cwd)
                cwd = d
        if skip_pattern:
            skip_pattern = False
            continue
        if commands is not None and cmd not in commands:   # только аргументы названных команд
            continue
        reads = BASH_LIST_CMDS | {"get-content", "gc", "type", "get-childitem", "gci", "dir", "set-location", "sl", "chdir", "push-location", "pushd"}
        if "/" not in t and (not powershell or "\\" not in t) and cmd not in (reads if powershell else BASH_LIST_CMDS):
            continue
        t = _literal_lead(t) if GLOB_CHARS & set(t) else t
        if not t:
            continue
        p = os.path.abspath(os.path.join(cwd, os.path.expanduser(t)))
        try:
            inside = os.path.normcase(os.path.commonpath([p, root])) == os.path.normcase(root)
        except ValueError:  # другой диск Windows
            inside = False
        if os.path.exists(p) and inside and p not in out:
            out.append(p)
    return out


def unwrap_shell(text: str) -> str:
    """`/bin/bash -lc "sed -n '1,20p' f.md"` → `sed -n '1,20p' f.md`.

    Codex заворачивает каждый вызов в оболочку; без снятия обёртки разбор путей видит
    только `bash` и `-lc`, и вход в узел не срабатывает вовсе.
    """
    import shlex
    ps = powershell_tokens(text)
    if ps and ps[0] == "&":
        ps = ps[1:]
    if ps and ps[0].replace("\\", "/").rsplit("/", 1)[-1].lower() in {"powershell", "pwsh", "powershell.exe", "pwsh.exe"}:
        for i, tok in enumerate(ps[:-1]):
            if tok.lower() in {"-command", "-c"}:
                if i + 2 == len(ps):
                    return str(ps[i + 1])
                if ps[i + 1].quoted:
                    return str(ps[i + 1]) + " " + text[ps[i + 2].start:]
                return text[ps[i + 1].start:]
        return text
    try:
        parts = shlex.split(text, posix=True)
    except ValueError:
        return text
    executable = ps[0].replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe") if ps else ""
    if len(parts) >= 3 and executable in ("bash", "sh", "zsh", "dash"):
        for i, tok in enumerate(parts[1:], start=1):
            if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", tok) and i + 1 < len(parts):
                return parts[i + 1]
    return text


def shell_text(ti: dict) -> str:
    """Текст команды из входа инструмента-оболочки.

    У Codex форма зависит от режима: прямая команда (`/bin/bash -lc "sed …"`) либо JS
    code-mode (`await tools.exec_command({cmd:"sed …"})`). Нужны пути в обоих случаях:
    из JS достаём аргумент вызова, с прямой команды снимаем обёртку оболочки, а если
    поле незнакомое — берём все строки входа и оставляем отбор путей `bash_paths`.
    """
    parts = [str(ti[k]) for k in SHELL_INPUT_KEYS if isinstance(ti.get(k), str)]
    if not parts:
        parts = [v for v in ti.values() if isinstance(v, str)]
    text = "\n".join(parts)
    inner = []
    for m in JS_EXEC_RE.finditer(text):
        quote, value = m.group(1), m.group(2)
        try:
            if quote == '"':
                value = json.loads(quote + value + quote)
            elif quote == "'":
                import ast
                value = ast.literal_eval(quote + value + quote)
            else:
                escapes = {"\\": "\\", "n": "\n", "r": "\r", "t": "\t", "`": "`"}
                value = re.sub(r"\\([\\nrt`])", lambda m: escapes[m.group(1)], value)
        except (ValueError, SyntaxError):
            pass
        inner.append(value)
    return vm_to_host("\n".join(unwrap_shell(t) for t in (inner or [text])))


def vm_to_host(text: str) -> str:
    """Cowork «Only on this computer»: bash исполняется в VM, подключённая папка там —
    `/sessions/<сессия>/mnt/<имя папки>`; хук живёт на хосте. Переводим в путь хоста
    по имени папки из CLAUDE_CODE_WORKSPACE_HOST_PATHS. Вне Cowork — без изменений."""
    if os.environ.get("CLAUDE_CODE_IS_COWORK") != "1" or "/mnt/" not in text:
        return text
    raw = (os.environ.get("CLAUDE_CODE_WORKSPACE_HOST_PATHS") or "").strip()
    folders = [raw] if os.path.isdir(raw) else raw.split("|")
    by_name: dict[str, str] = {}
    twins = set()
    for f in (x.strip().rstrip("/") for x in folders):
        if f and os.path.isdir(f):
            n = os.path.basename(f)
            if n in by_name and by_name[n] != f:
                twins.add(n)        # две папки с одним именем: путь VM неоднозначен — не переводим
            by_name[n] = f
    if twins:
        log("vm-path-ambiguous", names=sorted(twins))
    by_name = {n: f for n, f in by_name.items() if n not in twins}
    if not by_name:
        return text
    # путь VM — только с начала токена: подстрока внутри чужого пути не переводится
    rx = re.compile(r"(?<![^\s'\"`=(;&|<>])/sessions/[^/\s'\"]+/mnt/(" + "|".join(re.escape(n) for n in by_name)
                    + r")(?=[/\s'\"`;&|)]|$)")
    return rx.sub(lambda m: by_name[m.group(1)], text)


def targets_of(hook_input: dict, root: str) -> list[str]:
    """Цели обращения: Read — file_path; Grep — path; Glob — path + литеральное начало pattern;
    Bash и инструмент-оболочка Codex — пути пространства из текста команды."""
    ti = hook_input.get("tool_input")
    if not isinstance(ti, dict):
        return []
    name = hook_input.get("tool_name") or ""
    cwd = hook_input.get("cwd") or os.getcwd()
    if name == "Bash" or name in SHELL_TOOLS:
        # один путь для обоих харнесов: у Claude команда приходит как есть, у Codex —
        # в обёртке `/bin/bash -lc "…"` либо внутри JS code-mode; `shell_text` это снимает
        return bash_paths(shell_text(ti), cwd, root, powershell=powershell_input(ti, name))
    if name not in ENTER_TOOLS:                     # неизвестный инструмент: разобрать и запомнить
        text = shell_text(ti)
        if not text:
            log("enter-foreign-tool", tool=name, keys=sorted(ti)[:8], reason="no text in input")
            return []
        return bash_paths(text, cwd, root)
    t = target_of(hook_input)
    return [t] if t else []


def target_of(hook_input: dict) -> str | None:
    """Путь, к которому обратился инструмент: Read — file_path; Grep — path; Glob — path +
    литеральное начало pattern (агент пишет `00_компания/00_команда/*` без path)."""
    ti = hook_input.get("tool_input")
    if not isinstance(ti, dict):
        return None
    name = hook_input.get("tool_name") or ""
    cwd = hook_input.get("cwd") or os.getcwd()
    if name == "Read":
        target = ti.get("file_path")
    elif name in ("Glob", "Grep"):
        target = ti.get("path") or cwd
        if name == "Glob":
            lead = _literal_lead(str(ti.get("pattern") or ""))
            if lead:
                target = os.path.join(str(target), lead)
    else:
        return None
    if not target or not isinstance(target, str):
        return None
    return os.path.abspath(os.path.join(cwd, os.path.expanduser(target)))
