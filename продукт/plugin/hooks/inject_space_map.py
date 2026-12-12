#!/usr/bin/env python3
"""
Карта пространства в контекст сессии. Один скрипт, пять событий:

    inject_space_map.py first-prompt   # UserPromptSubmit: только на ПЕРВОМ промпте сессии
    inject_space_map.py post-whoami    # PostToolUse (matcher mcp__.*__whoami): персонализация
    inject_space_map.py post-update-me # PostToolUse (matcher mcp__.*__update_me): онбординг и настройки в кэш, без вывода
    inject_space_map.py node-enter     # PostToolUse (matcher Read|Glob|Grep|Bash): подкарта узла при входе
    inject_space_map.py compact        # SessionStart matcher=compact|clear: вернуть карту
    inject_space_map.py plain          # голый markdown в stdout (отладка; без маркера сессии)

Почему первый промпт, а не старт сессии: для человека это тот же
момент — до первого ответа, но к первому промпту уже подключён MCP, а в Cowork события
SessionStart нет. SessionStart остаётся для `compact`/`clear` — единственный механизм
вернуть контекст после сжатия (PostCompact контекст добавлять не умеет).

Кто пользователь — от платформы (`whoami`), не с машины. Персонализация детерминирована
хуком PostToolUse: он получает ответ `whoami` целиком (JSON), зовёт генератор без shell,
инжектит подкарту зоны и сохраняет личность для хуков этой сессии (state-каталог машины,
вне репозитория и Drive; ключ — session_id + корень пространства). Новая сессия
начинается с общей карты и вызывает `whoami`; после сжатия карта восстанавливается
из записи текущей сессии. Без MCP личность не угадывается.

Под строкой «За клавиатурой» — ближайшие этапы онбординга («два и два»): статус `onboarding`
из записи сессии × каталог этапов скилла `onboarding` (`space_map.onboarding_block`). Хук
берёт из `update_me` только статус. Личные настройки приходят модели в результате MCP;
после сжатия карта подсказывает один раз перечитать `whoami`.

Подкарта узла — при входе в узел. Узел — папка
верхнего уровня безусловно (кроме служебных, `_входящее`, `_архив` и их имён 4.x) **и** любая папка глубже
только при наличии `README.md` (`commercial/sales`, `customer-success/projects`):
границу вложенного узла задаёт README, а не overview — узел получает подкарту независимо от
того, юнит это (полноценный объект управления с менеджмент-китом) или нет; в подкарте узел с
китом помечен «юнит», без кита — «узел» (термины — канон scaffold). Верхний уровень — исключение
по замыслу, не забытая проверка: обход дерева не должен обрываться на папке без README. Первое
обращение к пути внутри узла — Read/Glob/Grep или Bash (пути вытаскиваются из команды, команда не
выполняется) —
даёт подкарту БЛИЖАЙШЕГО к цели узла (без карт пути до него; `SVAIB_MAP_NESTED` =
`0` / `chain` — другие формы для стенда). В подкарту входят и «Маршруты чтения» README узла
после фильтра (`SVAIB_MAP_ROUTES=0` выключает). Один раз на узел за сессию (маркер
`<state>/sessions/<sid>.node.<путь>-<hash>`), узлы зоны помечаются при доставке персональной
карты, после сжатия метки снимаются. Событие входа задаёт settings; хук читает
`hook_event_name` — на PreToolUse отдаёт тот же контекст до результата инструмента
(прод — PostToolUse).

Стабильная часть карты живёт в CLAUDE.md/AGENTS.md корня (свой заголовок раздела в каждом —
«## Карта пространства» / «## Space Map», текст — `space_map.py --print-model`) и приходит
каждый ход — хук её не дублирует; нет ни одного из двух заголовков — модель пространства
подаётся вместе с картой. Маркер — заголовок, а не HTML-комментарий: надёжнее и не портит вид
файла. Реестр скиллов в карту не входит (Claude Code показывает их в
системном промпте); стенд замера включает его через SVAIB_MAP_SKILLS=1. Генератор ищется
рядом с хуком (поставка плагином: `space_map.py`), затем в дереве репозитория — и
импортируется модулем: один процесс.

Любой сбой — stderr и код 0: деградирует автоматизация, сессия не блокируется.
Исходы пишутся в `<state>/space-map-hook.log` (строка на запуск, `ms` — от загрузки
генератора до сборки контекста; старт интерпретатора ~70 мс сверх) — чтобы было чем мерить
живую работу.
"""
from __future__ import annotations

import datetime
import importlib.util
import json
import os
import re
import sys
import time


HOOK_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HOOK_DIR)
try:
    import hook_space   # корень сессии — общий с хуками спецификации и учёта
    from hook_paths import (  # разбор обращений — библиотека; имена остаются и здесь для прежних импортёров
        GLOB_CHARS, ENTER_TOOLS, SHELL_TOOLS, SHELL_INPUT_KEYS, JS_EXEC_RE, BASH_LIST_CMDS, BASH_PATTERN_CMDS,
        _literal_lead, powershell_input, PowerShellToken, ps_operator, powershell_tokens,
        literal_powershell_command, powershell_literal_arrays, bash_paths, unwrap_shell, shell_text,
        vm_to_host, targets_of, target_of,
    )
except ImportError:     # неполная поставка: сбой ловит main, сессия не падает
    hook_space = None
GENERATOR_CANDIDATES = (
    os.path.join(HOOK_DIR, "space_map.py"),                                 # поставка плагином (рядом с хуком)
    os.path.join("product", "plugin", "hooks", "space_map.py"),             # репозиторий svaib: канон плагина
)
# Заголовок вместо HTML-комментария: ищем любой из двух в любом корневом
# файле — не привязываемся к имени файла (старый снимок мог получить чужой заголовок).
MODEL_HEADINGS = ("## Карта пространства", "## Space Map")
MARKER_TTL_DAYS = 7
SID_RE = re.compile(r"[^A-Za-z0-9_.-]")
SERVICE_DIRS = {"_templates", "_state", "node_modules", "_map", "__pycache__"}   # как в генераторе
NOT_NODES = {"_архив", "zz_archive", "_входящее", "_inbox"}        # карта их узлами не считает; 5.0 и 4.x
NODE_MARKER_FILE = "README.md"        # вложенный узел = папка с README.md, не с 01_overview.md


def nested_mode() -> str:
    """Подкарты вложенных узлов при входе:
    `0` — только узел верхнего уровня; `chain` — все узлы на пути сверху вниз;
    `nearest` — только ближайший к цели узел (без карт пути до него)."""
    v = os.environ.get("SVAIB_MAP_NESTED", "nearest").strip().lower()
    return {"0": "0", "off": "0", "1": "chain", "chain": "chain", "nearest": "nearest", "deepest": "nearest"}.get(v, "nearest")


NODE_LEAD = "`map_node: {node}` — адреса файлов узла бери отсюда, не угадывай."

ASK_WHOAMI = (
    "Пространство привязано к компании в серверной части svaib. Серверная часть сообщает, кто пользователь "
    "и какова его зона ответственности. **Вызови `whoami` (MCP svaib) первым действием**. "
    "До ответа не обращайся к пользователю по имени и не считай его владельцем пространства. "
    "Хук автоматически добавит персональную подкарту зоны в контекст; ничего копировать и запускать не нужно.\n\n"
    "Если `workspace.profile_path` в ответе пуст, спроси, где в пространстве лежит профиль сотрудника, "
    "и запиши путь через `update_me`. Если MCP svaib недоступен, не угадывай пользователя "
    "и не подставляй имя; при неясности спроси. Ошибку аргумента `company_id` исправь повтором без этого поля: "
    "хук возьмёт ID из привязки."
)
ASK_COMPANY = (
    "Пространство не привязано к компании svaib или привязка повреждена: работай с его файлами локально; "
    "серверную личность, членство и компанию не угадывай и не бери из родительской папки. "
    "Подключить аккаунт или компанию, исправить привязку — скилл `onboarding`, когда человек этого захочет."
)

# ---------------------------------------------------------------------------- инфраструктура

def state_dir() -> str:
    override = os.environ.get("SVAIB_STATE_DIR")  # стенд замера: свой каталог на прогон
    if override:
        return override
    if os.name == "nt":
        return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~/AppData/Local")), "svaib")
    return os.path.expanduser("~/.local/state/svaib")


def log(outcome: str, **kv) -> None:
    try:
        os.makedirs(state_dir(), exist_ok=True)
        rec = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
               "outcome": outcome, **kv}
        with open(os.path.join(state_dir(), "space-map-hook.log"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def find_root(start: str) -> str | None:
    return hook_space.find_root(start)


def _cowork_ambiguous(count: int, total: int, folders: list[str]) -> None:
    log("skip", reason="workspace folders: .svaib in %d of %d" % (count, total), folders=folders)
    print("inject_space_map: подключено %d папок, `.svaib/` в %d — не понять, какая из них пространство"
          % (total, count), file=sys.stderr)


def resolve_root(hook_input: dict, *, host: str = "auto") -> str | None:
    effective_host = host
    if host == "auto":
        try:
            from inject_company import detect_host
            effective_host = detect_host(hook_input)
        except (ImportError, OSError, ValueError):
            # Legacy local navigation may use native cwd, never inherited Claude
            # env. Personalization still checks the current workspace binding.
            cwd = hook_input.get("cwd") if isinstance(hook_input, dict) else None
            if not isinstance(cwd, str) or not os.path.isabs(cwd) or not os.path.isdir(cwd):
                return None
            return hook_space.resolve_root(hook_input, _cowork_ambiguous,
                                           use_claude_env=False)
    if effective_host == "claude" and os.environ.get("CLAUDE_CODE_IS_COWORK") == "1":
        return hook_space.workspace_root(_cowork_ambiguous)
    return hook_space.resolve_root(hook_input, _cowork_ambiguous,
                                   use_claude_env=effective_host not in {"codex", "pi"})


def load_generator(root: str):
    for cand in GENERATOR_CANDIDATES:
        path = cand if os.path.isabs(cand) else os.path.join(root, cand)
        if os.path.isfile(path):
            spec = importlib.util.spec_from_file_location("svaib_space_map", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    return None


def model_in_root(root: str) -> bool:
    for name in hook_space.ROOT_MARKERS:
        try:
            with open(os.path.join(root, name), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        # якорь к началу строки: голая подстрока ловила бы «### Карта пространства»
        if any(re.search(r"^" + re.escape(h) + r"\s*$", text, re.M) for h in MODEL_HEADINGS):
            return True
    return False


# ---------------------------------------------------------------------------- маркер первого промпта

def marker_path(session_id: str) -> str:
    sid = SID_RE.sub("_", session_id)[:80]
    return os.path.join(state_dir(), "sessions", f"{sid}.first-prompt")


def marker_exists(session_id: str) -> bool:
    return os.path.exists(marker_path(session_id))


def marker_set(session_id: str) -> bool:
    """Атомарно: True — поставили мы, False — уже стоял. Ставится ПОСЛЕ успешной сборки."""
    p = marker_path(session_id)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    try:
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    os.close(fd)
    return True


def node_key(hook_input: dict) -> str:
    """Ключ меток подкарт: у субагента — свой. Хост даёт субагенту session_id родителя и agent_id
    (Claude Code и Codex, зонд 28.09); без agent_id скаут забирал подкарты у основного агента."""
    sid = SID_RE.sub("_", hook_input.get("session_id") or "")[:80]
    agent = SID_RE.sub("_", hook_input.get("agent_id") or "")[:40]
    return f"{sid}.{agent}" if agent and sid else sid


def node_marker_path(session_id: str, node: str) -> str:
    import hashlib
    sid = SID_RE.sub("_", session_id)[:121]
    raw = os.path.normcase(node).replace(os.sep, "/").strip("/")
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:8]
    # хеш — за пределами усечения: длинный путь резать можно, хеш — нет,
    # иначе разные узлы с общим префиксом длиннее ~50 символов делят один файл-маркер
    readable = SID_RE.sub("_", raw.replace("/", "__"))[:50]
    return os.path.join(state_dir(), "sessions", f"{sid}.node.{readable}-{digest}")


def node_marker_exists(session_id: str, node: str) -> bool:
    return os.path.exists(node_marker_path(session_id, node))


def node_marker_set(session_id: str, node: str) -> bool:
    """Атомарно, как маркер первого промпта: True — поставили мы."""
    p = node_marker_path(session_id, node)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    try:
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    os.close(fd)
    return True


def node_markers_clear(session_id: str) -> None:
    """После сжатия подкарты узлов из контекста ушли — пустить их снова (и субагентам сессии)."""
    sid = SID_RE.sub("_", session_id)[:80]
    d = os.path.join(state_dir(), "sessions")
    try:
        for name in os.listdir(d):
            if name.startswith(f"{sid}.") and ".node." in name:
                os.remove(os.path.join(d, name))
    except OSError:
        pass


def node_of(root: str, target: str) -> str | None:
    """Узел верхнего уровня, внутри которого лежит target; None — корень, файл корня,
    служебное, скрытое или вне пространства."""
    try:
        rel = os.path.relpath(target, root)
    except ValueError:  # Windows: обращение на другом диске не относится к пространству
        return None
    first = rel.split(os.sep)[0]
    if rel.startswith("..") or first in (".", "") or first.startswith(".") \
            or first in SERVICE_DIRS or first in NOT_NODES:
        return None
    return first if os.path.isdir(os.path.join(root, first)) else None


def nodes_of(root: str, target: str) -> list[str]:
    """Узлы на пути к target сверху вниз: верхний уровень + каждая папка глубже с
    README.md (вложенный узел: commercial/sales, customer-success/projects) —
    юнит это или нет, не важно, важно наличие своей карты.
    Папка-цель (Glob/Grep по каталогу) тоже считается входом в неё."""
    top = node_of(root, target)
    if not top:
        return []
    nodes = [top]
    mode = nested_mode()
    if mode == "0":
        return nodes
    parts = os.path.relpath(target, root).split(os.sep)
    cur = os.path.join(root, top)
    for seg in parts[1:]:
        if seg.startswith(".") or seg in SERVICE_DIRS or seg in NOT_NODES:
            break
        cur = os.path.join(cur, seg)
        if not os.path.isdir(cur):
            break
        if os.path.isfile(os.path.join(cur, NODE_MARKER_FILE)):
            nodes.append(os.path.relpath(cur, root).replace(os.sep, "/"))
    return nodes[-1:] if mode == "nearest" else nodes


def gc_markers() -> None:
    d = os.path.join(state_dir(), "sessions")
    try:
        cutoff = time.time() - MARKER_TTL_DAYS * 86400
        for name in os.listdir(d):
            p = os.path.join(d, name)
            if os.path.getmtime(p) < cutoff:
                os.remove(p)
    except OSError:
        pass


# ---------------------------------------------------------------------------- сборка контекста

def map_context(gen, root: str, when: str, ask: bool, session_id: str = "", *,
                identity_allowed: bool = True, company_ready: bool = True,
                with_personal: bool = True, compacted: bool = False) -> tuple[str, dict]:
    """Карта (персональная после whoami в этой сессии, иначе общая)."""
    from pathlib import Path
    base = Path(root)
    identity = gen.read_session(session_id, base) if identity_allowed else None
    no_model = model_in_root(root)
    personal = bool(identity)
    units = list(identity.get("units") or []) if personal else []
    body = gen.emit_text(base, focus=units, no_model=no_model,
                         no_skills=os.environ.get("SVAIB_MAP_SKILLS") != "1")
    if personal:
        zone = ("зона " + " · ".join(f"`{u}/`" for u in units)) if units else "объекты управления зоны не выведены"
        head = (f"## Карта пространства {when}\n\n"
                f"{gen.who_line(identity['subject'], identity.get('name', ''))}, профиль "
                f"`{identity.get('profile_path') or '—'}`, {zone} — личность установлена через `whoami` в этой сессии.")
        if not units:   # до блоков ниже: иначе фраза приклеивается к хвосту последнего из них
            head += (" Объекты управления зоны не выведены — работай по общей карте: подкарта узла придёт "
                     "при первом обращении к его файлам.")
        head += (f"{gen.keyboard_line(identity.get('name', ''))}{gen.onboarding_block(identity)}"
                 f"{gen.preferences_note(compacted=compacted)}"
                 f"{gen.profile_excerpt(base, identity.get('profile_path', '')) if with_personal else ''}")
    else:
        head = (f"## Карта пространства {when}\n\n"
                f"`map_profile: general` — карта общая, пользователь не установлен.")
        if ask:
            head += "\n\n" + (ASK_WHOAMI if company_ready else ASK_COMPANY)
    meta = {"profile": identity["subject"] if personal else "general", "units": units, "no_model": no_model}
    if body.startswith("## Карта пространства"):
        body = body.split("\n", 1)[1].lstrip("\n")  # H2 генератора — лишний, заголовок даёт хук
    goals = gen.goals_context(base, identity.get("profile_path", ""), units,
                              identity.get("unit_source", "")) if personal and with_personal else ""
    rules = gen.space_rules(base)
    return head + ("\n\n" + goals if goals else "") + "\n\n" + body + ("\n\n" + rules if rules else ""), meta


def personalize_context(gen, root: str, hook_input: dict, personal: bool = True) -> tuple[str, dict]:
    from pathlib import Path
    who = gen.parse_whoami(hook_input.get("tool_response"))
    text, rec = gen.personalize(Path(root), who, personal=personal)
    try:
        gen.write_session(hook_input.get("session_id") or "", Path(root), rec)
    except OSError as exc:
        log("skip", mode="post-whoami", reason=f"session write failed: {exc}")
    return "## Персонализация карты (после `whoami`)\n\n" + text, {"profile": who["subject"], "units": rec["units"]}


def personal_context(gen, root: str, mode: str, identity: dict | None) -> str:
    """Профиль или цели зоны — каждый своей строкой контекста: вместе с картой они не влезают
    в лимит одной команды хука у Claude Code и Codex."""
    from pathlib import Path
    if not identity:
        return ""
    base = Path(root)
    if mode == "profile":
        text = gen.profile_excerpt(base, identity.get("profile_path", "")).lstrip("\n")
        return f"## Профиль сотрудника\n\n{text}" if text else ""
    units, source = identity.get("units"), identity.get("unit_source")
    if units is None:   # ответ whoami: юниты считаем сами — запись сессии пишет параллельная команда
        units, source = gen.zone_units(base, identity)
    text = gen.goals_context(base, identity.get("profile_path", ""), units, source or "")
    return gen.fit_context(text)[0] if text else ""


def node_context(gen, root: str, node: str) -> str:
    from pathlib import Path
    body = gen.emit_node_text(Path(root), node)
    if body.startswith("## Карта узла"):
        body = body.split("\n", 1)[1].lstrip("\n")
    return f"## Подкарта узла `{node}/`\n\n" + NODE_LEAD.format(node=node) + "\n\n" + body


def start_context() -> str:
    try:
        with open(os.path.join(HOOK_DIR, "space-start.md"), encoding="utf-8") as f:
            return hook_space.absolute_links(HOOK_DIR, f.read().strip())
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeError) as exc:
        log("start-context-error", error=str(exc))
        return ""


def with_start_context(gen, context: str, *, limit: bool) -> tuple[str, list[str]]:
    hint = start_context()
    suffix = f"\n\n{hint}" if hint else ""
    dropped: list[str] = []
    if limit:
        context, dropped = gen.fit_context(context, gen.CONTEXT_LIMIT - len(suffix))
    return context + suffix, dropped


def emit(context: str, event: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": context}},
                     ensure_ascii=False))


EVENT = {"first-prompt": "UserPromptSubmit", "post-whoami": "PostToolUse", "node-enter": "PostToolUse",
         "compact": "SessionStart"}
# Профиль и цели зоны идут отдельными командами на whoami и после сжатия: у Claude Code и Codex
# лимит — на строку одной команды. Pi вызывает те же обработчики последовательно
# и сохраняет их результаты одним снимком для каждого запроса модели.


MODES = ("first-prompt", "post-whoami", "post-update-me", "node-enter", "compact", "plain", "refresh", "profile", "goals")
def svaib_operation(value) -> str | None:
    try:
        from inject_company import tool_operation
        return tool_operation(value)
    except ImportError:
        return None


def company_view(hook_input: dict, root: str, host: str = "auto"):
    """Read the current file binding without session authority or history."""
    from pathlib import Path
    from company_context import inspect_context
    return inspect_context(Path(root))


def identity_matches_company(identity: dict | None, view, tool_input=None) -> bool:
    if not identity or view.status != "bound" or not view.company_id:
        return False
    if identity.get("tenant") != view.company_id:
        return False
    if identity.get("company_id") not in (None, "", view.company_id):
        return False
    if isinstance(tool_input, dict) and tool_input.get("company_id") not in (None, "", view.company_id):
        return False
    return True


def reading_preferences_page(tool_input) -> bool:
    return isinstance(tool_input, dict) and "preferences_offset" in tool_input


def run(mode: str, hook_input: dict, *, host: str = "auto") -> None:
    sid = hook_input.get("session_id") or ""
    nkey = node_key(hook_input)
    if mode not in MODES:
        log("skip", mode=mode, reason="unknown mode")
        print(f"inject_space_map: неизвестный режим {mode!r}; ожидается один из {MODES}", file=sys.stderr)
        return
    if mode == "first-prompt":
        if not sid:
            log("skip", mode=mode, reason="no session_id")
            return
        if host != "pi" and marker_exists(sid):
            return
    operation = svaib_operation(hook_input.get("tool_name"))
    if operation == "whoami" and reading_preferences_page(hook_input.get("tool_input")):
        return  # A page is text, not identity; never touch the current map.
    fallback = False
    if mode == "node-enter" and operation == "whoami":
        # Codex: отдельной регистрации на whoami у него нет, вызов приходит сюда —
        # персонализация та же, что у Claude по matcher `mcp__.*__whoami`
        mode, fallback = "post-whoami", True
    # В Pi мост вызывает те же отдельные обработчики. Запасной маршрут CC/Codex,
    # пришедший мимо matcher whoami, сохраняет прежнюю подачу профиля и целей в карте.
    inline_personal = fallback and host != "pi"
    if mode == "node-enter" and operation == "update_me":
        mode = "post-update-me"   # то же для update_me
    root = resolve_root(hook_input, host=host)
    if not root:
        if mode == "node-enter":
            return  # чтение вне пространства — не наше дело, лог не засорять
        # вне пространства svaib хук молчит: плагин стоит во всех папках человека,
        # и в чужом проекте карта и подсказки svaib только мешают
        log("skip", mode=mode, reason="no root", cwd=hook_input.get("cwd"))
        return
    nodes: list[str] = []
    event = EVENT.get(mode, "PostToolUse")
    if mode == "node-enter":
        tool = hook_input.get("tool_name") or ""
        # вход слушают чтение и поиск Claude плюс инструмент-оболочка чужого харнеса (Codex)
        if not sid or (tool not in ENTER_TOOLS and tool not in SHELL_TOOLS):
            if sid and tool and tool not in ENTER_TOOLS:
                log("enter-skip", tool=tool, reason="инструмент не слушается")
            return
        event = hook_input.get("hook_event_name") or "PostToolUse"   # событие задаёт settings: Pre или Post
        for t in targets_of(hook_input, root):
            for n in nodes_of(root, t):
                if n not in nodes and not node_marker_exists(nkey, n):
                    nodes.append(n)
        if not nodes:
            return
    t0 = time.monotonic()
    gen = load_generator(root)
    if gen is None:
        log("skip", mode=mode, reason="no generator", root=root)
        print("inject_space_map: генератор карты не найден — карта не подана", file=sys.stderr)
        return
    view = None
    if mode != "node-enter":
        try:
            view = company_view(hook_input, root, host)
        except (ImportError, OSError, ValueError) as exc:
            # Missing context code is a partial package, not legacy authority.
            log("skip", mode=mode, reason=f"company context unavailable: {exc}")
        if mode in ("post-whoami", "post-update-me"):
            expected = "whoami" if mode == "post-whoami" else "update_me"
            if operation != expected:
                return
            from pathlib import Path
            identity = (gen.parse_whoami(hook_input.get("tool_response")) if mode == "post-whoami"
                        else gen.read_session(sid, Path(root)))
            if view is None or not identity_matches_company(identity, view, hook_input.get("tool_input")):
                log("skip", mode=mode, reason="identity company context mismatch")
                if mode == "post-whoami":
                    context, _ = map_context(gen, root, "после `whoami`", ask=True, session_id=sid,
                                             identity_allowed=False, company_ready=False)
                    context, _ = with_start_context(gen, context, limit=host != "pi")
                    emit(context, event)
                return
    if mode in ("profile", "goals"):
        from pathlib import Path
        if (hook_input.get("hook_event_name") or "PostToolUse") == "PostToolUse":
            if operation != "whoami":
                return
            identity, tool_input = gen.parse_whoami(hook_input.get("tool_response")), hook_input.get("tool_input")
        else:
            identity, tool_input = gen.read_session(sid, Path(root)), None
        if view is None or not identity_matches_company(identity, view, tool_input):
            log("skip", mode=mode, reason="identity company context mismatch")
            return
        context = personal_context(gen, root, mode, identity)
        if context:
            emit(context, hook_input.get("hook_event_name") or "PostToolUse")
        log("ok" if context else "skip", stage="generation", mode=mode,
            hook_event=hook_input.get("hook_event_name") or "PostToolUse", session_id=sid,
            request_id=hook_input.get("request_id"), event_id=hook_input.get("event_id"), root=root, chars=len(context))
        return
    if mode == "post-update-me":
        from pathlib import Path
        ok = gen.apply_update_me(Path(root), sid, hook_input.get("tool_response"))
        log("ok" if ok else "skip", mode=mode, root=root, session_updated=ok)
        return
    if mode == "post-whoami":
        context, meta = personalize_context(gen, root, hook_input, personal=inline_personal)
    elif mode == "node-enter":
        context, meta = "\n\n".join(node_context(gen, root, n) for n in nodes), {"node": "+".join(nodes), "event": event, "tool": tool}
    else:
        when = {"compact": "после сжатия контекста", "refresh": "после обновления источников"}.get(
            mode, "на текущей ветке" if host == "pi" else "на первом запросе сессии")
        from pathlib import Path
        identity_ok = view is not None and identity_matches_company(gen.read_session(sid, Path(root)), view)
        ready = view is not None and view.status == "bound" and bool(view.company_id)
        context, meta = map_context(gen, root, when, ask=(mode != "plain"), session_id=sid,
                                    identity_allowed=identity_ok, company_ready=ready,
                                    with_personal=inline_personal or mode == "plain",
                                    compacted=mode == "compact")
    if mode in ("first-prompt", "post-whoami", "compact", "refresh"):
        context, dropped = with_start_context(gen, context, limit=host != "pi" and mode != "refresh")
        if dropped:
            meta = dict(meta, dropped=dropped)
    if mode == "first-prompt" and host != "pi" and not marker_set(sid):
        return  # параллельный запуск уже доставил
    if mode == "node-enter":
        won = [n for n in nodes if node_marker_set(nkey, n)]
        if not won:
            return  # параллельный вызов уже доставил все подкарты
        if won != nodes:   # часть подкарт доставил параллельный вызов — отдаём только свои
            context, meta = "\n\n".join(node_context(gen, root, n) for n in won), dict(meta, node="+".join(won))
    if mode == "plain":
        print(context)
    else:
        emit(context, event)
    log("ok", stage="generation", mode=mode, hook_event=event, session_id=sid,
        request_id=hook_input.get("request_id"), event_id=hook_input.get("event_id"),
        root=root, ms=int((time.monotonic() - t0) * 1000), chars=len(context), **meta)
    if sid and mode in ("first-prompt", "post-whoami", "compact"):
        if mode == "compact" or (mode == "first-prompt" and host == "pi"):
            node_markers_clear(sid)          # старый снимок ушёл — подкарты можно подать снова
        for u in meta.get("units") or []:    # подкарты зоны уже в контексте — при входе не дублировать
            if u not in (meta.get("dropped") or []):   # снятые лимитом придут при входе в узел
                node_marker_set(nkey, u)
    if mode == "first-prompt":
        gc_markers()


def main():
    mode = sys.argv[1].lower() if len(sys.argv) > 1 else "first-prompt"
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    try:   # чтение и разбор ввода — внутри той же границы: битый байт в stdin не роняет хук
        raw = sys.stdin.read()
        host = sys.argv[2] if len(sys.argv) > 2 else "auto"
        run(mode, json.loads(raw) if raw.strip() else {}, host=host)
    except Exception as e:  # noqa: BLE001 — хук не имеет права уронить сессию
        log("error", mode=mode, error=f"{type(e).__name__}: {e}")
        print(f"inject_space_map: {type(e).__name__}: {e}", file=sys.stderr)
    sys.exit(0)


if __name__ == "__main__":
    main()
