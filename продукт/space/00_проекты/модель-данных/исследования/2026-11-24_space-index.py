#!/usr/bin/env python3
"""Пилот локального индекса пространства svaib — тест 2026-11-24.

Правда — в Markdown. Скрипт без модели собирает из файлов текущей работы
(02_active.md) таблицу задач в SQLite и отвечает на готовые вопросы.
Перед каждым вопросом перечитывает только изменённые файлы.
Индекс лежит вне git: ~/.cache/svaib/space-index.sqlite; удалить можно в любой момент.
Результаты теста — раздел «Тест индекса 2026-11-24» в 2026-11-24_space-storage-markdown-vs-db.md.

Запуск из корня пространства: python3 product/_inbox/2026-11-24_space-index.py кто Эрик

Команды:
  кто <имя>        открытые задачи человека            (who)
  узел <папка>     открытые задачи папки и вложенных   (node)
  пробелы          задачи без ответственного или срока (gaps)
  покрытие         сколько распознано                  (stats)
  пересобрать      удалить индекс и собрать заново     (rebuild)
"""
import datetime
import os
import re
import sqlite3
import sys
import time

ROOT = os.environ.get("SPACE_ROOT", os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))
DB = os.environ.get("SPACE_INDEX", os.path.expanduser("~/.cache/svaib/space-index.sqlite"))

# Не задачи пространства: архив, зеркала клиентов, прогоны, шаблоны и код плагина.
SKIP_DIRS = {"zz_archive", "clients-scaffold", "_plugin-release", "evals", "runs", "run",
             "experiments", "sandbox", "tests", "fixtures", "node_modules"}
SKIP_PREFIXES = ("product/plugin", "product/methodology")

DATE = r"\d{4}-\d{2}-\d{2}"
TASK_RE = re.compile(r"^([ \t]*)- \[( |x|X)\]\s+(.*)$")
HEAD_RE = re.compile(r"^(#{2,3})\s+(.*)$")
LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
NO_DUE_RE = re.compile(r"срок не (назначен|назван|определ)|без срока", re.I)


# ---------- обход ----------

def walk_sources():
    """Файлы текущей работы и профили людей с временем изменения."""
    out = {}
    for d, dirs, files in os.walk(ROOT):
        rel_d = os.path.relpath(d, ROOT)
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
        if rel_d.startswith(SKIP_PREFIXES):
            dirs[:] = []
            continue
        for f in files:
            rel = os.path.normpath(os.path.join(rel_d, f))
            is_active = f == "02_active.md"
            is_profile = (rel.startswith("01_company/02_team/") and f == "01_profile.md") or \
                         (rel.startswith("clients/list/") and f == "profile.md")
            if is_active or is_profile:
                out[rel] = ("active" if is_active else "profile", os.path.getmtime(os.path.join(ROOT, rel)))
    return out


# ---------- люди ----------

def read_people(sources):
    people = []  # (имя, полное имя, папка, профиль)
    for rel, (kind, _) in sources.items():
        if kind != "profile":
            continue
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            m = re.search(r'^title:\s*"?([^"\n]+)', fh.read(4000), re.M)
        if not m:
            continue
        full = re.split(r"\s+[—-]\s+", m.group(1))[0].strip()
        people.append((full.split()[0], full, os.path.dirname(rel), rel))
    return people


# ---------- разбор файла ----------

def clean(text):
    text = LINK_RE.sub(r"\1", text)
    return text.replace("**", "").replace("`", "").strip()


def owner_clause(sentences, names_re):
    """Предложение, которое начинается с имени: «Эрик, срок не назначен», «Виктор и Эрик, планёрка …»."""
    clause = re.compile(r"^(" + names_re + r")((?:\s*(?:,|и)\s*(?:" + names_re + r"))*)\s*(?:[,.;]|$)(.*)")
    lead = re.match(r"^(" + names_re + r")\s*:", sentences[0])  # «Эрик: доисследовать …»
    if lead:
        return [lead.group(1)], ""
    for s in sentences[1:] if len(sentences) > 1 else sentences:
        m = clause.match(s)
        if m:
            names = re.findall(names_re, m.group(1) + m.group(2))
            return names, m.group(3)
    return None, None


def due_from(text):
    """Срок из текста: «до 2026-11-29», «срок 2026-11-29», «неделя 2026-11-23 — 2026-11-29», «неделя с 2026-11-09»."""
    t = re.sub(r"✅\s*" + DATE, "", text)
    m = re.search(r"(" + DATE + r")\s*(?:—|–|-|…|\.\.\.)\s*(" + DATE + r")", t)
    if m:
        return m.group(2)
    m = re.search(r"недел\w*\s+с\s+(" + DATE + r")", t)
    if m:
        d = datetime.date.fromisoformat(m.group(1)) + datetime.timedelta(days=6)
        return d.isoformat()
    m = re.search(r"(?:до|срок:*|к)\s*(" + DATE + r")", t)
    if m:
        return m.group(1)
    m = re.search(r"(?:до|срок:*|к)\s*(\d{2})\.(\d{2})\.(\d{4})", t)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return None


def parse_file(rel, people):
    first_names = sorted({p[0] for p in people}, key=len, reverse=True)
    names_re = "|".join(re.escape(n) for n in first_names)
    # Личный актив сотрудника — его задачи. Досье клиента — нет: там профиль контакта клиента.
    folder_owner = next((p[0] for p in people
                         if p[2].startswith("01_company/02_team/") and rel.startswith(p[2] + "/")), None)

    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        lines = fh.read().splitlines()

    legend = {}
    for ln in lines[:40]:
        if "Маркер" in ln:
            for sym, name in re.findall(r"(\S)\s+(" + names_re + r")\b", ln.split(":", 1)[-1]):
                legend[sym] = name

    tasks, h2, h3, heading_owner, stack = [], "", "", None, []
    for no, raw in enumerate(lines, 1):
        hm = HEAD_RE.match(raw)
        if hm:
            title = clean(hm.group(2))
            if len(hm.group(1)) == 2:
                h2, h3 = title, ""
            else:
                h3 = title
            bare = re.sub(r"[^\w\s]", "", title).strip()
            heading_owner = bare if bare in first_names else None
            stack = []
            continue
        tm = TASK_RE.match(raw)
        if not tm:
            continue
        indent = tm.group(1)
        level = indent.count("\t") + indent.count(" ") // 2
        status = "open" if tm.group(2) == " " else "done"
        body = tm.group(3)
        text = clean(body)
        if re.match(r"\{[^}]+\}", text):  # строка шаблона: «{Задача} — отв. {имя}»
            continue
        kind = "вопрос" if re.search(r"вопрос", h2 + " " + h3, re.I) else "задача"
        sentences = re.split(r"(?<=[.;])\s+", text)

        owners, src, tail = [], None, ""
        m = re.search(r"\bотв\.\s*([^.;]+)", text, re.I)
        if (m and re.match(r"\s*не назнач", m.group(1), re.I)) or \
                re.search(r"ответственн\w*(\s+и\s+срок)?\s+не\s+назнач", text, re.I):
            src = "не назначен"
        elif m and re.findall(names_re, m.group(1)):
            owners, src, tail = re.findall(names_re, m.group(1)), "отв.", m.group(1)
        if not src and legend:
            lead = re.match(r"^((?:\s|" + "|".join(map(re.escape, legend)) + r")+)", body)
            if lead:
                owners = [legend[s] for s in legend if s in lead.group(1)]
                src = "маркер" if owners else None
        if not src:
            names, t = owner_clause(sentences, names_re)
            if names:
                owners, src, tail = names, "имя в задаче", t
        while stack and stack[-1][0] >= level:
            stack.pop()
        parent = stack[-1] if stack else None
        if not src and heading_owner:
            owners, src = [heading_owner], "заголовок"
        if not src and parent and parent[2]:
            owners, src = parent[2], "от родителя"
        if not src and folder_owner:
            owners, src = [folder_owner], "папка человека"

        due, due_src = None, None
        if NO_DUE_RE.search(text):
            due_src = "не назначен"
        else:
            due = due_from(tail) or due_from(text)
            if due:
                due_src = "в задаче"
            elif parent and parent[3]:
                due, due_src = parent[3], "от родителя"

        tasks.append(dict(line=no, level=level, parent_line=parent[1] if parent else None, kind=kind,
                          section=" / ".join(x for x in (h2, h3) if x), status=status, text=text,
                          owners=sorted(set(owners)), owner_src=src, due=due, due_src=due_src))
        stack.append((level, no, sorted(set(owners)), due))
    return tasks


# ---------- база ----------

SCHEMA = """
CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, kind TEXT, mtime REAL);
CREATE TABLE IF NOT EXISTS people(name TEXT, full_name TEXT, folder TEXT, profile TEXT);
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, file TEXT, line INT, node TEXT, section TEXT,
  level INT, parent_line INT, kind TEXT, status TEXT, text TEXT, owners TEXT, owner_src TEXT, due TEXT, due_src TEXT);
CREATE TABLE IF NOT EXISTS task_owner(task_id INT, person TEXT);
CREATE INDEX IF NOT EXISTS ix_owner ON task_owner(person);
CREATE INDEX IF NOT EXISTS ix_node ON tasks(node);
"""


def sync(con):
    """Перечитать только изменённые файлы. Изменился профиль — пересобрать всё: от него зависят имена."""
    t0 = time.perf_counter()
    con.executescript(SCHEMA)
    known = {p: (k, m) for p, k, m in con.execute("SELECT path, kind, mtime FROM files")}
    now = walk_sources()
    profiles_changed = any(k == "profile" and known.get(p) != (k, m) for p, (k, m) in now.items()) or \
        any(k == "profile" and p not in now for p, (k, m) in known.items())
    if profiles_changed:
        con.executescript("DELETE FROM files; DELETE FROM tasks; DELETE FROM task_owner; DELETE FROM people;")
        known = {}
        people = read_people(now)
        con.executemany("INSERT INTO people VALUES (?,?,?,?)", people)
    people = list(con.execute("SELECT name, full_name, folder, profile FROM people"))

    changed = [p for p, v in now.items() if v[0] == "active" and known.get(p) != v]
    removed = [p for p in known if p not in now]
    for p in changed + removed:
        ids = [r[0] for r in con.execute("SELECT id FROM tasks WHERE file=?", (p,))]
        con.executemany("DELETE FROM task_owner WHERE task_id=?", [(i,) for i in ids])
        con.execute("DELETE FROM tasks WHERE file=?", (p,))
        con.execute("DELETE FROM files WHERE path=?", (p,))
    for p in changed:
        for t in parse_file(p, people):
            cur = con.execute(
                "INSERT INTO tasks(file,line,node,section,level,parent_line,kind,status,text,owners,owner_src,due,due_src)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (p, t["line"], os.path.dirname(p), t["section"], t["level"], t["parent_line"], t["kind"], t["status"],
                 t["text"], ", ".join(t["owners"]), t["owner_src"], t["due"], t["due_src"]))
            con.executemany("INSERT INTO task_owner VALUES (?,?)", [(cur.lastrowid, o) for o in t["owners"]])
    for p, (k, m) in now.items():
        if p in changed or (k == "profile" and known.get(p) != (k, m)):
            con.execute("INSERT OR REPLACE INTO files VALUES (?,?,?)", (p, k, m))
    con.commit()
    ms = (time.perf_counter() - t0) * 1000
    print(f"[индекс: перечитано файлов {len(changed)}, удалено {len(removed)}, {ms:.0f} мс]", file=sys.stderr)


# ---------- вывод ----------

def show(rows):
    out = []
    for file, line, owners, due, text in rows:
        short = text if len(text) <= 150 else text[:147] + "…"
        out.append(f"{owners or '—'} · {('до ' + due) if due else 'без срока'} · {file}:{line}\n    {short}")
    body = "\n".join(out)
    print(body)
    print(f"\n{len(rows)} задач · ответ {len(body)} символов")


Q = "SELECT t.file, t.line, t.owners, t.due, t.text FROM tasks t "


def cmd_who(con, name):
    rows = con.execute(Q + "JOIN task_owner o ON o.task_id=t.id WHERE t.status='open' AND t.kind='задача' AND o.person=? "
                       "ORDER BY t.due IS NULL, t.due, t.file, t.line", (name,)).fetchall()
    show(rows)


def cmd_node(con, node):
    node = node.strip("/")
    rows = con.execute(Q + "WHERE t.status='open' AND t.kind='задача' AND (t.node=? OR t.node LIKE ?) ORDER BY t.file, t.line",
                       (node, node + "/%")).fetchall()
    show(rows)


def cmd_gaps(con):
    rows = con.execute(Q + "WHERE t.status='open' AND t.kind='задача' AND t.level=0 AND t.owners='' ORDER BY t.file, t.line").fetchall()
    print("Без ответственного:")
    show(rows)
    n = con.execute("SELECT count(*) FROM tasks WHERE status='open' AND kind='задача' AND level=0 AND due IS NULL").fetchone()[0]
    print(f"Без срока (включая «срок не назначен»): {n} задач верхнего уровня")


def cmd_stats(con):
    total, top = con.execute("SELECT count(*), sum(level=0) FROM tasks WHERE status='open' AND kind='задача'").fetchone()
    questions = con.execute("SELECT count(*) FROM tasks WHERE status='open' AND kind='вопрос'").fetchone()[0]
    files = con.execute("SELECT count(*) FROM files WHERE kind='active'").fetchone()[0]
    people = con.execute("SELECT count(*) FROM people").fetchone()[0]
    print(f"Файлов текущей работы: {files} · людей из профилей: {people}")
    print(f"Открытых задач: {total}, из них верхнего уровня: {top} · открытых вопросов: {questions}\n")
    print("Ответственный — откуда распознан (открытые задачи):")
    for src, n in con.execute("SELECT coalesce(owner_src,'не распознан'), count(*) FROM tasks "
                              "WHERE status='open' AND kind='задача' GROUP BY 1 ORDER BY 2 DESC"):
        print(f"  {src:<16} {n:>4}  {n * 100 // total:>3}%")
    print("\nСрок — откуда распознан:")
    for src, n in con.execute("SELECT coalesce(due_src,'не найден'), count(*) FROM tasks "
                              "WHERE status='open' AND kind='задача' GROUP BY 1 ORDER BY 2 DESC"):
        print(f"  {src:<16} {n:>4}  {n * 100 // total:>3}%")
    print("\nЗадачи по людям:")
    for p, n in con.execute("SELECT o.person, count(*) FROM task_owner o JOIN tasks t ON t.id=o.task_id "
                            "WHERE t.status='open' AND t.kind='задача' GROUP BY 1 ORDER BY 2 DESC"):
        print(f"  {p:<12} {n:>4}")


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "помощь"):
        print(__doc__)
        return
    cmd, args = argv[0], argv[1:]
    if cmd in ("пересобрать", "rebuild"):
        if os.path.exists(DB):
            os.remove(DB)
        print("Индекс удалён, собираю заново.", file=sys.stderr)
        cmd = "покрытие"
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    con = sqlite3.connect(DB)
    sync(con)
    if cmd in ("кто", "who"):
        cmd_who(con, " ".join(args))
    elif cmd in ("узел", "node"):
        cmd_node(con, " ".join(args))
    elif cmd in ("пробелы", "gaps"):
        cmd_gaps(con)
    elif cmd in ("покрытие", "stats"):
        cmd_stats(con)
    else:
        print(f"Нет команды «{cmd}».\n{__doc__}")


if __name__ == "__main__":
    main(sys.argv[1:])
