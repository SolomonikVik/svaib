#!/usr/bin/env python3
"""Карта пространства — генератор (поставка клиенту).

Собирает карту из дерева управленческого пространства: корень (юниты с миссиями и
составом менеджмент-кита, файлы корня, покрытие), подкарта узла (файлы с миссиями,
подпапки, датированные группы), персональная подкарта зоны по ответу `whoami`.
Ничего в пространство не пишет: карта печатается в stdout или отдаётся хуку
`inject_space_map.py` (лежит рядом) как модуль — один процесс на вызов.

  ./space_map.py --base <корень> --emit [--focus dev,lab] [--no-model] [--no-skills]
  ./space_map.py --base <корень> --emit-node dev
  ./space_map.py --base <корень> --personalize --whoami-file <json>
  ./space_map.py --base <корень> --print-model          # стабильный блок корневого файла
  ./space_map.py --base <корень> --write-model          # переписать его в AGENTS.md
  ./space_map.py --base <корень> --cache-json --session-id <id>  # личность текущей сессии

Python 3.9+, stdlib.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

MARK_BEGIN = "<!-- SPACE-MAP:BEGIN generated -->"
MARK_END = "<!-- SPACE-MAP:END -->"
DATED_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")
SERVICE_DIRS = {"_templates", "_state", "node_modules", "_map", "__pycache__"}
ROOT_BUDGET_LINES = 60
NODE_BUDGET_LINES = 50

# SPACE-SPEC:BEGIN generated — dev/plugin-builder/space_spec_block.py write
SPEC_BLOCK = """\
### Из чего состоит

- **Объекты управления** — то, чем компания управляет как отдельным целым, со своим ответственным и своими целями: направление, подразделение, филиал, продукт, крупный проект, компания целиком и другие. Объект — папка.
  - Компания целиком — всегда `00_компания/`; это не место для всего, что не разложено по другим папкам. Остальные объекты компания называет сама: `маркетинг/`.
  - Объекты верхнего уровня лежат в корне рядом с `00_компания/`, объект внутри другого — в папке вышестоящего объекта.
  - В папке объекта — файл навигации и вводная, по мере работы — остальные обзорные файлы, папки управления, служебные и обычные папки, вложенные объекты. У компании вводной нет: её роль играют видение, цели и стратегия.
  - Папку объекта агент и код узнают по обзорным файлам.
- **Обзорные файлы** — по ним быстро понимают, что происходит с объектом, и подхватывают управление с того места, где остановились:
  - `_вводная.md` — самое главное об объекте: что это, кто отвечает, куда идёт и почему; пока у темы нет своего файла, она коротко записана здесь, появился файл — остаётся ссылка; остальные обзорные файлы появляются по ходу работы;
  - `_делаем.md` — что в работе сейчас: задачи, открытые вопросы, повестка ближайшей встречи;
  - `_планы.md` — что дальше, после текущего цикла: план и идеи;
  - `_решения.md` — что решили, кто принял и почему;
  - `_хроника.md` — что происходило и когда, без оценки, приблизило ли это к цели.

  Делаем и планы делит текущий цикл работы, а не дата.
- **Папки управления** — по папке на ракурс управления, то есть на сторону управления объектом со своим главным вопросом; в любом объекте они одинаковы. Папку заводят, когда есть что положить, даже ради одного файла; файлы ракурса лежат только в ней. Семь ракурсов ложатся на шесть папок:
  - стратегия — `00_стратегия/`: видение, цели, стратегия;
  - цели и показатели — цель объекта, её связь с другой целью и целевые значения — в его вводной, а когда появился файл целей — в `00_стратегия/цели.md`; у компании они всегда там; показатели и их источники — в `00_показатели/`;
  - команда, оргструктура и ответственность — `00_команда/` у того объекта, где ведут работу с командой: оргструктура, профили и папки сотрудников;
  - финансы — `00_финансы/`: как зарабатываем — модель, статьи, рентабельность;
  - проекты — `00_проекты/`: по папке на проект; у проекта, которым управляют отдельно, свои обзорные файлы;
  - процессы — `00_процессы/`: повторяемая работа и регламенты, файл или папка на процесс;
  - ритм управления — своей папки нет: встречи лежат в служебной `_встречи/`.

  Значения показателей и финансов — в источниках, в папках управления — их смысл и ссылки на источник. Папка управления, которой стали управлять отдельно, получает обзорные файлы и становится объектом, не меняя имени.
- **Служебные папки** — для работы самого пространства:
  - `_входящее/` — неразобранное: пришло и ещё не разложено по местам; не источник правды;
  - `_встречи/` — по папке на встречу, имя — дата и тип встречи, при нужде — периодичность, объект и тема: `2026-08-27_еженедельная-планерка-продукта_релиз-0-5`; внутри `повестка.md`, `транскрипт.md`, `саммари.md` — что было на встрече, источник правды о ней, `протокол.md` — для участников;
  - `_личное/` — то, что видят только сотрудник и его агент; одна на сотрудника, в его папке в `00_команда/`;
  - `_архив/` — то, что уже не действует;
  - служебное агента, не про бизнес, — латиницей с точкой: `.svaib/` — правила компании для агента, надстройки компании к скиллам, находки, телеметрия и прочие служебные данные svaib; `.agents/skills/` — собственные скиллы компании.
- **Обычные папки** — любые папки, которые компания заводит сама: документы, договоры, выгрузки, материалы; их устройство канон не задаёт. Имя без знака ещё не отличает обычную папку от объекта управления. В разговоре с людьми компании — «ваши папки».
- **Файл навигации** — `README.md`: что в папке лежит, что читать для какой задачи, куда класть новое, какие правила здесь действуют. В папке объекта он есть всегда, в остальных — когда без него непонятно, что внутри. README описывает папку, вводная — сам объект.

### Имена

- Знаки отличают части канона от своего компании:
  - `_` — обзорные файлы и служебные папки;
  - `00_` — компания и папки управления;
  - без знака — канонические файлы внутри частей, например `README.md`, `цели.md`, файлы встречи, и всё своё компании, в том числе с её номерами `01_`, `02_`.
- Имена со знаками — закрытый список: новое добавляют только решением. Канонические имена в чистом виде компания для своего не занимает, в том числе слова обзорных файлов без знака — `вводная.md`, `делаем.md`; с приставкой или другими словами — можно.
- Новое агент называет словом, которым руководитель сам называет вещь: по-русски или прижившимся заимствованием кириллицей, без транслита; строчными буквами, слова через дефис, «ё» — как «е». Латиницей — только техническое, с чем человек не работает: `README.md`, папки с точкой. Датированное начинается с даты: `ГГГГ-ММ-ДД_…`.

### Файлы и записи

- **Файл** — страница; его адрес — полный путь от корня. Разросшийся файл разворачивается в папку с тем же именем. В файле:
  - **метаданные** в шапке: поле `title` есть у каждого файла и коротко говорит, что в файле и зачем; остальные поля задаёт спецификация файла;
  - **разделы H2**: в каждом — описание, одна запись или несколько; заголовок раздела понятен и без его текста;
  - **записи** — управленческие сущности, единицы управленческой информации одного типа: цель, решение, задача, показатель, открытый вопрос и другие (каталог сущностей). Сущность — одна запись в каноническом файле своего типа, какой где — в частях выше. Сущность со встречи тоже идёт в свой файл, а не остаётся только в саммари.
- **Канонические файлы и папки** повторяются по пространству и устроены одинаково: обзорные файлы, `цели.md`, профиль сотрудника, папка встречи и её файлы и другие. У каждого вида есть спецификация и шаблон.
- **Управленческое представление** — понятная картина нужной части бизнеса для конкретной задачи, человека и момента: отчёт, повестка, дашборд. Его собирают из файлов; например, прогресс объекта — из хроники относительно его цели. Ошибку исправляют в файле, а не в представлении.
- **Связи** — вложенность папок, ссылки в тексте и поля-ссылки в метаданных: ответственный, участники, объект.

### Где место материала

Любой материал — сущность, встреча, документ — лежит в одном месте; другие места ссылаются на него, а не копируют его.

- Материал лежит у того объекта, где им управляют, даже если он касается и других объектов.
- Единого такого объекта нет — материал лежит в ближайшей общей родительской папке затронутых объектов; если это корень — в `00_компания/`.
- Объект ясен, а подходящей папки или файла у него нет — агент предлагает создать их в папке этого объекта.
- Непонятно, к какому объекту относится материал, — агент спрашивает.
- Неразобранное кладут в ближайшее `_входящее/` вверх по дереву папок, в крайнем случае — в корневое.

### Как агент читает

- На старте агент получает карту пространства, при первом обращении к папке — её подкарту. Карту собирает код из полей `title` и файлов README; в ней адреса и миссии, без содержания.
- Карты нет — агент начинает с корневого README. У папки нет README — агент читает README ближайшей родительской папки и список файлов в самой папке.
- Есть скилл с готовым маршрутом — агент идёт по этому маршруту: маршрут обязателен, а поиск только дополняет его. Маршрут называет виды файлов и мест, а адрес агент находит по карте.
- Скилла с маршрутом нет — агент ищет сам:
  - что с объектом — начиная с вводной, дальше нужный обзорный файл или папка управления;
  - нужное место — по карте, дальше README → файл → нужный раздел по заголовкам H2; файл выбирает по полному пути и `title`, не открывая;
  - свежий материал с датой в имени — по списку файлов в папке;
  - тему, которая есть в нескольких файлах, — узким поиском или через скаута, отдельного агента поиска. Скауту агент передаёт вопрос, известные адреса и границу поиска.
- Адрес агент берёт из карты, README, ссылки или найденного, а не угадывает.
- Чего нет в карте, агент проверяет по самой папке, прежде чем сказать «нет». Если карта расходится с диском, прав диск.
- О содержании агент утверждает только то, что прочитал сам или через скаута.
- То, на чём держится вывод, агент сверяет по каноническому месту, а не по копии, представлению, входящему или архиву.
- Агент продолжает искать, пока следующий источник может изменить вывод.

### Как агент пишет

- Место записи агент берёт из маршрута скилла, а без маршрута определяет по разделу «Где место материала».
- Перед записью агент читает README папки назначения — нет его, то README ближайшей родительской папки — и раздел `## Правила файла` в самом файле, если такой раздел есть. README и этот раздел уточняют место и сильнее общих правил.
- Агент пишет по спецификации файла — при записи в канонический файл её подаёт код, — а новое создаёт по шаблону.
- В пространство агент возвращает результат — решения, проверенные факты, выводы, — а не ход рассуждений.
- Если агент создал, перенёс, переименовал или удалил файл, он поправляет README затронутых папок и ссылки на старый адрес. Форму файла проверяет код.
- Расхождение самого пространства с каноном — битая ссылка, файл не на своём месте, нужный перенос:
  - всё для починки понятно — агент сразу предлагает починку; перенос, переименование и удаление — после согласия пользователя;
  - для починки нужно разобраться — агент записывает находку в `.svaib/findings.md` и попутно не чинит.
- Устройством пространства занимаются скиллы `space-…`: шаблоны, развёртывание нового, наведение порядка, правки по материалу."""
# SPACE-SPEC:END

SPEC_POINTER = ("Устройство пространства — части, имена, место материала, как читать и писать — задаёт раздел "
                "«Карта пространства» корневого `AGENTS.md` каркаса svaib; в этом пространстве его нет — "
                "развернуть каркас помогает скилл `space-scaffold`.")

# Техника чтения и границы карты — то, чего нет в спецификации пространства.
MODEL_BLOCK = """\
### Карта и чтение

Оглавление файла — поиск строк `^## ` с номерами строк; читай только нужный диапазон.
Файл длиннее ~150 строк без оглавления целиком не читай.
Нет `title` — файл узнавай по H1. Кандидатов из поиска или из папки без подкарты сверяй
одним поиском `^title:` по папке.
Отвечая про устройство и состав объекта, опирайся на метку «объект: …» в карте: после неё
перечислены найденные обзорные файлы, папки показателей и команды и встречи; «вводной нет» — находка. Пометка «узел» —
вложенная папка со своей подкартой; обращением к её файлам считается и поиск, и команда.
Учёт скиллов в `.svaib/usage/` дописывает плагин — не правь его и сохраняй вместе с работой.

**Границы карты.** {built}Глубина — объекты управления и их первый уровень.{coverage}"""

# Строка, зовущая скаута пространства. Замеры показали, что субагент сам
# почти никогда не запускается (3 прогона из 36), а по прямой просьбе даёт лучшую верность
# и вчетверо меньшее окно координатора; скаут с правилами карты (`agents/svaib-scout.md`)
# читает вчетверо меньше типового. Строка включена по умолчанию и едет
# клиентам со скаутом. Выключить: `SVAIB_MAP_SCOUT=0`.
SCOUT_BLOCK = """\
**Скаут** — субагент `svaib-scout`, приезжает с плагином svaib; широкий обход файлов отдавай ему,
он возвращает сводку с адресами. Его нет в среде — отдай поиск встроенному субагенту:
в Codex это `multi_agent`; нет и его — ищи сам узким запросом по названным адресам."""

# Один текст для Claude и Codex — инструкция живёт в AGENTS.md,
# CLAUDE.md импортирует её.


# Метка карты — правило доставки хуками (whoami, подкарта при входе); одна для Claude и Codex.
LABEL_BLOCK = """\
**`map_profile` в контексте.** Динамическую карту узнавай по отдельной строке с `map_profile` и значением профиля, поданной хуком; упоминания метки в этой инструкции картой не считаются. Кто пользователь — имя, профиль, зона — бери из неё. `map_profile` нет или он `general` — сначала проверь привязку `.svaib/platform.json` ближайшего пространства.

Привязка — файл `.svaib/platform.json` с компанией svaib, к которой относится пространство. Без привязки работай с файлами пространства локально; подключение аккаунта и компании ведёт скилл `onboarding`."""

# Раздел стабильной модели — в AGENTS.md корня (канон scaffold: инструкция в AGENTS.md,
# CLAUDE.md — импорт `@AGENTS.md`; один текст для обеих платформ)
ROOT_MODEL_TARGETS = (("AGENTS.md", "## Карта пространства"),)


def model_text() -> str:
    """Стабильная часть карты для корневого файла — единственный источник текста."""
    parts = [SPEC_BLOCK, MODEL_BLOCK.format(
        built="Дата сборки и покрытие — в динамической части. ", coverage="")]
    if scout_enabled():
        parts.append(SCOUT_BLOCK)
    parts.append(LABEL_BLOCK)
    return "\n\n".join(parts)


def write_model(base: Path) -> list[str]:
    """Переписать раздел стабильной модели в AGENTS.md корня: от заголовка до
    следующего `## `. Файла или заголовка нет — пропуск (раздел не вставляется молча).
    Операция подготовки шаблона и эталона новой, ещё не выпущенной миграции:
    `space_map.py --base <папка-шаблона> --write-model`. Установленный AGENTS.md
    обновляется миграцией из плагина. С `SVAIB_MAP_SCOUT=0` абзац скаута выпадет."""
    report = []
    for name, heading in ROOT_MODEL_TARGETS:
        fp = base / name
        if not fp.is_file():
            report.append(f"{name}: нет файла — пропущен")
            continue
        lines = fp.read_text(encoding="utf-8").split("\n")
        try:
            start = next(i for i, l in enumerate(lines) if l.rstrip() == heading)
        except StopIteration:
            report.append(f"{name}: нет заголовка «{heading}» — пропущен")
            continue
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        new = lines[:start] + [heading, ""] + model_text().split("\n") + [""] + lines[end:]
        if new == lines:
            report.append(f"{name}: без изменений")
            continue
        tmp = fp.with_name(fp.name + ".tmp")
        tmp.write_text("\n".join(new), encoding="utf-8")
        os.replace(tmp, fp)
        report.append(f"{name}: раздел «{heading}» переписан")
    return report


def scout_enabled() -> bool:
    """Строка о скауте в карте: по умолчанию включена, `SVAIB_MAP_SCOUT=0` выключает."""
    return os.environ.get("SVAIB_MAP_SCOUT", "1") != "0"


# Блок «подкарта по требованию» — в emit-режиме юнитовые CLAUDE.md не пишутся,
# подкарту узла вне зоны агент получает вызовом генератора
ON_DEMAND_BLOCK = """\
**Подкарта узла вне зоны** (файлы с миссиями, подпапки, датированные группы) —
по требованию: `python3 "{tool}" --base "{base}" --emit-node <узел>` (Bash, ~0.1 с,
печатает карту, ничего не пишет). Заходя в узел вне зоны по вопросу о его
устройстве или составе — сначала возьми его подкарту, потом читай файлы."""


def coverage_line(base: Path, units, listed_files: int) -> str:
    """Карта перечисляет верхние юниты; файлы в ней — выборка без обхода дерева."""
    return (f" Показаны все объекты управления верхнего уровня ({len(units)}) и выборка файлов с адресами ({listed_files}). "
            "Полное дерево проверяй по списку файлов и папок.")


def read_head(path: Path, limit: int = 40):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return [next(f, "") for _ in range(limit)]
    except OSError:
        return []


def mission_of_file(path: Path, with_desc: bool = False) -> str | None:
    """title из YAML, иначе H1; при with_desc — плюс description, если несёт новое."""
    lines = read_head(path)
    title = desc = None
    if lines and lines[0].strip() == "---":
        for l in lines[1:]:
            if l.strip() == "---":
                break
            m = re.match(r'^title:\s*"?(.+?)"?\s*$', l)
            if m:
                title = m.group(1).strip()
            m = re.match(r'^description:\s*"?(.+?)"?\s*$', l)
            if m:
                desc = m.group(1).strip()
    if not title:
        title = next((l[2:].strip() for l in lines if l.startswith("# ")), None)
    if with_desc and desc and title and desc[:40] != title[:40]:
        return f"{title} · {desc[:110]}"
    return title or (desc if with_desc else None)


# Имена каркаса 5.0 (решения 2026-11-17 и 2026-11-18): панель и служебные — с `_`, компания и
# ракурсы — с `00_`, всё по-русски. Имена 4.x рядом — до переезда живых пространств: код понимает
# оба, у клиентов и у нас. Каждое новое имя — первым: при обоих на диске прав новый.
PANEL = (  # (метка в карте, новое имя, старое имя) — объект узнаётся по этим пяти файлам
    ("вводная", "_вводная", "01_overview"), ("делаем", "_делаем", "02_active"),
    ("планы", "_планы", "03_backlog"), ("хроника", "_хроника", "04_progress"),
    ("решения", "_решения", "05_decisions"),
)
OVERVIEW_FILES = ("_вводная.md", "01_overview.md")
STRATEGIC_DIRS = ("00_стратегия", "01_strategic")
COMPANY_DIRS = ("00_компания", "01_company")
GOAL_FILES = ("цели.md", "goal.md")
ARCHIVE_DIRS = ("_архив", "zz_archive")
INBOX_DIRS = ("_входящее", "_inbox")

CANON_DIR_MISSIONS = {
    "00_стратегия": "стратегия: курс и цели",
    "00_команда": "команда: оргструктура и профили",
    "00_показатели": "показатели",
    "00_финансы": "финансы",
    "00_проекты": "проекты",
    "00_процессы": "процессы",
    "_встречи": "память встреч",
    "_решения": "решения",
    "_хроника": "прогресс",
    "клиенты": "клиентские досье",
    # 4.x — до переезда живых пространств
    "02_team": "команда: оргструктура и профили",
    "03_metrics": "показатели",
    "finance": "финансы",
    "meetings": "память встреч",
    "projects": "проекты",
    "05_decisions": "решения",
    "clients": "клиентские досье",
}


def mission_of_dir(d: Path) -> str | None:
    for cand in ("README.md", *OVERVIEW_FILES):
        p = d / cand
        if p.exists():
            m = mission_of_file(p)
            if m:
                return m
    return CANON_DIR_MISSIONS.get(d.name)


def md_files(d: Path):
    return sorted(p for p in d.iterdir() if p.is_file() and p.suffix == ".md")


def subdirs(d: Path):
    return sorted(
        p for p in d.iterdir()
        if p.is_dir() and not p.name.startswith(".") and p.name not in SERVICE_DIRS
    )


def dated_dirs(d: Path) -> list:
    return [p for p in subdirs(d) if DATED_RE.match(p.name)]


def dated_summary(files, dirs=()) -> str | None:
    """Датированные файлы и папки — одной строкой: встреча с 4.2 — папка, а не файл."""
    df = [f.name for f in files if DATED_RE.match(f.name)]
    dd = [p.name for p in dirs if DATED_RE.match(p.name)]
    dated = sorted(df + dd)
    if len(dated) < 3:
        return None
    kind = "файлов и папок" if df and dd else ("папок" if dd else "файлов")
    return f"{len(dated)} датированных {kind}, {dated[0][:10]} … {dated[-1][:10]} — свежий выбирай листингом"


# Состав kit: панель и ракурсы, которые показываем рядом с ней. Метка — одна на
# элемент при любом из имён.
KIT_ELEMENTS = [
    *(((new, old), label) for label, new, old in PANEL),
    (("00_показатели", "03_metrics"), "показатели"), (("00_команда", "02_team"), "команда"),
    (("_встречи", "meetings"), "встречи"),
]
KIT_ORDER = ("вводная", "делаем", "планы", "показатели", "хроника", "решения", "команда", "встречи")


NODE_MARKER_FILE = "README.md"        # узел = папка с README.md, не с 01_overview.md (тот же предикат в хуке).
                                       # Узел — любая управляемая папка со своей картой (канон scaffold); юнит —
                                       # узел с менеджмент-китом, полноценный объект управления (не путать: NODE_MARKER_FILE
                                       # задаёт границу узла, а не юнита).
NODE_EXCLUDED = {*ARCHIVE_DIRS, *INBOX_DIRS}  # служебные — карта их узлами не считает (тот же NOT_NODES, что в хуке)


def kit_of(d: Path) -> str | None:
    """Фактический состав менеджмент-кита папки — из дерева, не из канона.

    Объект управления узнаётся по файлам панели (канон «Знаки в именах»): ракурс
    или встречи без единого файла панели объекта не делают — kit тогда не показан.
    """
    found = set()
    for stems, label in KIT_ELEMENTS:
        if any((d / f"{stem}.md").exists() or (d / stem).is_dir() for stem in stems):
            found.add(label)
    company = d.name in COMPANY_DIRS
    if not found & {label for label, _, _ in PANEL} and not (company and found):
        return None   # компания — объект и без обзорных файлов: вводной у неё нет по канону
    kit = "·".join(label for label in KIT_ORDER if label in found)
    # вводная есть у каждого объекта (спецификация вводной); её не ждём у компании и папок сотрудников.
    # Папка управления с обзорными файлами — объект: ею управляют отдельно, вводная ей нужна
    exempt = company or d.parent.name in ("00_команда", "02_team")
    return kit if "вводная" in found or exempt else kit + " — вводной нет"


def describe_dir_line(d: Path, base: Path) -> str:
    rel = d.relative_to(base)
    mission = mission_of_dir(d)
    if d.name in ARCHIVE_DIRS:
        return f"- `{rel}/` — архив, только по явной надобности"
    if d.name in INBOX_DIRS:
        return f"- `{rel}/` — входящее до разбора"
    kit = kit_of(d)
    kit_part = f" (объект: {kit})" if kit else ""
    return f"- `{rel}/` — {mission or d.name}{kit_part}"


# ---------------------------------------------------------------------------
# Маршруты чтения из README узла. В подкарту идёт
# только кастомная логика узла — то, что из дерева не выводится: цепочки из ≥2 целей,
# цели вне узла, указатели на раздел файла, условия, «читать первым», внешние ссылки.
# Строки уровня канона («Войти → 01_overview», «Что в работе → 02_active») и строки с
# одной целью-файлом без оговорок отбрасываются — их несут стабильный блок и миссии
# файлов в подкарте. Каждая цель проверяется по дереву: битые строки выбрасываются,
# счётчик «проверены M из N» — признак честности. По умолчанию
# включено; SVAIB_MAP_ROUTES=0 выключает (стенд, откат). Маршруты README корня — с корневой картой.
# ---------------------------------------------------------------------------

ROUTES_HEAD_RE = re.compile(r"^##+\s*(?:.*маршрут.*чтен.*|.*чтен.*маршрут.*|reading routes?.*)$", re.I | re.M)
ROUTE_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)|`([^`]+)`")
ROUTE_COND_RE = re.compile(r"(?<!\w)(если|когда|кроме|не из|затем|сначала|потом|перед|после|первым|только|по умолчанию|обязательно|раздел|секци|глава)(?!\w)", re.I)
KIT_NAMES = {"README.md", *(f"{n}.md" for _, new, old in PANEL for n in (new, old)),
             *(n for stems, _ in KIT_ELEMENTS for n in stems), *NODE_EXCLUDED, "_templates"}
ROUTES_MAX_LINES = 8


def routes_enabled() -> bool:
    return os.environ.get("SVAIB_MAP_ROUTES", "1").strip().lower() not in ("0", "false", "off")


def _looks_like_path(t: str) -> bool:
    return " " not in t and ("/" in t or t.endswith(".md"))   # `Grep '^## ' x.md` — команда, не путь


def _route_targets(line: str) -> list[str]:
    """Цели строки: markdown-ссылки и backtick-пути (backtick без «/» и «.md» — не путь, а имя: не цель)."""
    out = []
    for a, b in ROUTE_LINK_RE.findall(line):
        t = (a or b or "").strip()
        if not t or t.startswith("#"):
            continue
        if b and not a and not _looks_like_path(t) and not t.startswith("http"):
            continue
        out.append(t)
    return out


def _route_is_custom(line: str, targets: list[str]) -> bool:
    """Кастомная логика юнита, а не дубль канона/структуры."""
    if ROUTE_COND_RE.search(line):
        return True
    local = [t for t in targets if not t.startswith("http")]
    if any(t.startswith("http") for t in targets):
        return True
    if len(local) >= 2 or "../" in line:
        return True
    if not local:
        return False
    t = local[0].split("#")[0].rstrip("/")
    if "{" in t:                              # `{project}/01_overview.md` — шаблон канона
        return False
    name = t.split("/")[-1]
    if name in KIT_NAMES or t.endswith("/README.md"):
        return False                          # один китовый адрес — канон / структура
    return "/" in t                           # один файл своей папки — миссию несёт подкарта; путь вглубь — берём


def node_routes(node: Path, base: Path) -> str | None:
    """Раздел «Маршруты чтения» README узла после фильтра и проверки целей по дереву."""
    readme = node / "README.md"
    if not readme.is_file():
        return None
    text = readme.read_text(encoding="utf-8", errors="replace")
    m = ROUTES_HEAD_RE.search(text)
    if not m:
        return None
    body = text[m.end():]
    nxt = re.search(r"^#{1,6}\s", body, re.M)   # любой заголовок закрывает секцию (### тоже)
    body = body[:nxt.start()] if nxt else body
    kept = []
    for raw in body.splitlines():
        line = raw.strip()
        if not (line.startswith(("-", "*")) or re.match(r"^\d+[.)]", line)):
            continue
        targets = _route_targets(line)
        if not _route_is_custom(line, targets):
            continue
        def _rel(t: str) -> str | None:
            """Путь цели от корня пространства; None — цели нет в дереве или она вне пространства."""
            p = (node / t.split("#")[0]).resolve()
            try:
                rel = p.relative_to(base.resolve()).as_posix()
            except ValueError:
                return None                       # ../ за пределы пространства — битая цель
            return rel if p.exists() else None
        ok = all(t.startswith("http") or "{" in t or _rel(t) is not None for t in targets)
        if not ok:
            continue
        # адреса — от корня пространства: ссылки и backtick-пути README относительны папке узла
        def _abs(mm):
            t = (mm.group(1) or mm.group(2) or "").strip()
            if not t or t.startswith(("http", "#")) or "{" in t or (mm.group(2) and not _looks_like_path(t)):
                return mm.group(0)
            rel = _rel(t)
            if rel is None:
                return mm.group(0)
            frag = "#" + t.split("#", 1)[1] if "#" in t else ""
            return f"`{rel}{frag}`"
        line = ROUTE_LINK_RE.sub(_abs, line)
        kept.append("- " + line.lstrip("-* ").strip())
    if not kept:
        return None
    head = "**Маршруты узла** (из README):"
    return "\n".join([head] + kept[:ROUTES_MAX_LINES]
                     + ([f"- … ещё {len(kept) - ROUTES_MAX_LINES} — в README узла"] if len(kept) > ROUTES_MAX_LINES else []))


def node_map(node: Path, base: Path, deep: bool = False) -> str:
    lines = ["## Карта узла", ""]
    mission = mission_of_dir(node)
    rel = node.resolve().relative_to(base.resolve()).as_posix() if base.resolve() in node.resolve().parents else node.name
    if mission:
        lines.append(f"**{rel}/** — {mission}")
        lines.append("")
    files = md_files(node)
    ds = dated_summary(files, dated_dirs(node))
    plain = [f for f in files if not (DATED_RE.match(f.name) and ds)
             and f.name not in ("CLAUDE.md", "AGENTS.md")]
    for f in plain[:15]:
        m = mission_of_file(f, with_desc=True)
        lines.append(f"- `{f.name}` — {m}" if m else f"- `{f.name}`")
    if len(plain) > 15:
        lines.append(f"- … ещё файлов: {len(plain) - 15} — смотри листингом")
    if ds:
        lines.append(f"- {ds}")
    if (node / ".svaib").is_dir():                     # скрытая, но на неё ведут маршруты корня
        lines.append("- `.svaib/` — служебное агента: правила владельца, находки, учёт скиллов, версия пространства")
    for sd in subdirs(node):
        if ds and DATED_RE.match(sd.name):
            continue                                   # датированная папка — в строке сводки выше
        sfiles = md_files(sd)
        sds = dated_summary(sfiles, dated_dirs(sd))
        m = mission_of_dir(sd)
        # служебные — не узлы даже с README/китом, вход туда не даёт хук (NOT_NODES)
        is_node = sd.name not in NODE_EXCLUDED and (sd / NODE_MARKER_FILE).is_file()
        kit = kit_of(sd) if is_node else None          # кит показываем только у узла со своей картой
        kit_part = f"объект: {kit}" if kit else ("узел" if is_node else "")
        if sd.name in ARCHIVE_DIRS:
            lines.append(f"- `{sd.name}/` — архив, только по явной надобности")
        elif sd.name in INBOX_DIRS:
            lines.append(f"- `{sd.name}/` — входящее до разбора")
        elif sds:
            tag = f" ({kit_part})" if kit_part else ""   # пометка не терялась у датированных групп
            lines.append(f"- `{sd.name}/` — {m or sd.name}: {sds}{tag}")
        else:
            tag = f" ({kit_part})" if kit_part else ""
            lines.append(f"- `{sd.name}/` — {m or sd.name}{tag}")
        if deep and not sds and sd.name not in ARCHIVE_DIRS:
            for f in sfiles[:8]:
                fm = mission_of_file(f)
                lines.append(f"  - `{sd.name}/{f.name}`" + (f" — {fm}" if fm else ""))
    budget = NODE_BUDGET_LINES * (2 if deep else 1)
    if len(lines) > budget:
        lines = lines[:budget] + ["- … подкарта обрезана бюджетом строк — остальное листингом"]
    if routes_enabled():   # маршруты — сверх бюджета дерева, у них свой потолок ROUTES_MAX_LINES
        rt = node_routes(node, base)
        if rt:
            lines.append("")
            lines.extend(rt.split("\n"))
    lines.append("")
    lines.append("Карта неполная: содержимое на следующих уровнях проверяй по списку файлов и папок. «В карте нет» ≠ «нет».")
    return "\n".join(lines)


ADDR_RE = re.compile(r"^\s*- `[^`]+\.md`", re.M)


def count_addresses(text: str) -> int:
    return len(ADDR_RE.findall(text))


def root_map(base: Path, date: str, single: bool = False, coverage: str = "",
             emit: bool = False, model: bool = True) -> str:
    lines = ["## Карта пространства", ""]
    if model:
        # Спецификация пространства в лимит контекста хука не входит (9,5 тыс. знаков при лимите 9 тыс.) —
        # она живёт в AGENTS.md; здесь — указатель и техника чтения.
        lines.append(SPEC_POINTER + "\n\n" + MODEL_BLOCK.format(built=f"Карта собрана из дерева {date}. ", coverage=coverage))
    else:  # стабильный блок живёт в корневом файле пространства и приходит каждый ход — не дублировать
        lines.append(f"Карта собрана по дереву на {date}. Глубина — объекты управления и их первый уровень.{coverage}")
    lines.append("")
    where = (" (подробные карты — ниже):" if single
             # emit без модели — доставка хуками (Claude Code): подкарта узла придёт при входе;
             # emit с моделью — сред без хуков (Codex/Cursor): подкарта по требованию (ON_DEMAND_BLOCK)
             else " (подкарты зоны — ниже, остальных объектов — при первом обращении к файлам узла):" if emit and not model
             else " (подкарты зоны — ниже, остальных — по требованию: `--emit-node <узел>`):" if emit
             else " (подробная карта — в `CLAUDE.md` объекта):")
    lines.append("**Объекты управления**" + where)
    lines.append("")
    for d in subdirs(base):
        lines.append(describe_dir_line(d, base))
    root_files = md_files(base)
    named = [f for f in root_files if f.name not in ("CLAUDE.md", "AGENTS.md")]
    if named:
        lines.append("")
        lines.append("**Файлы корня:**")
        for f in named[:8]:
            m = mission_of_file(f)
            lines.append(f"- `{f.name}` — {m}" if m else f"- `{f.name}`")
    budget = ROOT_BUDGET_LINES + 20
    if len(lines) > budget:
        lines = lines[:budget] + ["- … карта обрезана бюджетом строк — остальное листингом"]
    return "\n".join(lines)


def first_sentence(text: str, cap: int = 160) -> str:
    text = " ".join(text.split())
    for sep in (". ", "! "):
        i = text.find(sep)
        if 0 < i < cap:
            return text[: i + 1]
    if len(text) <= cap:
        return text
    return text[:cap].rsplit(" ", 1)[0] + "…"


def skill_description(head: str) -> str:
    m = re.search(r"^description:\s*(.+)$", head, re.M)
    if not m:
        return ""
    val = m.group(1).strip().strip('"')
    if val in (">", ">-", "|", "|-"):  # multiline YAML — берём первую строку блока
        after = head[m.end():]
        for l in after.split("\n"):
            if l.strip():
                return l.strip()
        return ""
    return val


VARIANT_SUFFIXES = ("-beta", "-v2", "-v3", "-new", "-old", "-legacy", "-experimental")


def skills_registry(base: Path) -> str | None:
    """Реестр инструментов из .claude/skills/*/SKILL.md — выводится из дерева.

    Курация вариантов — тоже из дерева: если рядом с `X` лежит `X-beta`/`X-v2`,
    головным считается `X`, вариант помечается."""
    items = {}
    for sk in sorted(base.glob(".claude/skills/*/SKILL.md")):
        head = "".join(read_head(sk, 30))
        name = re.search(r"^name:\s*(.+)$", head, re.M)
        label = (name.group(1) if name else sk.parent.name).strip().strip('"')
        items[label] = first_sentence(skill_description(head))
    if not items:
        return None
    rows = []
    for label, desc in items.items():
        mark = ""
        for suf in VARIANT_SUFFIXES:
            if label.endswith(suf) and label[: -len(suf)] in items:
                mark = f" ❗️вариант; головной — `{label[: -len(suf)]}`"
                break
        rows.append(f"- `{label}` — {desc}{mark}")
    return "**Инструменты (скиллы `.claude/skills/`):**\n\n" + "\n".join(rows)


# ---------------------------------------------------------------------------
# Идентичность от платформы, запись сессии на машине
#
# «Кто» приходит из MCP `whoami` (subject, tenant, profile_path, about). Ответ
# ловит PostToolUse-хук и отдаёт сюда JSON целиком — без интерполяции в shell.
# Генератор по profile_path читает профиль в пространстве и выводит юниты зоны;
# хук сохраняет результат для этой сессии в state-каталоге машины. Ключ —
# session_id + корень пространства; новая сессия всегда узнаёт пользователя через MCP.
# ---------------------------------------------------------------------------

SESSION_VERSION = 1


def state_dir() -> Path:
    override = os.environ.get("SVAIB_STATE_DIR")  # стенд замера: свой каталог на прогон
    if override:
        return Path(override)
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "svaib"
    return Path.home() / ".local" / "state" / "svaib"


def session_path(session_id: str, base: Path) -> Path | None:
    if not session_id:
        return None
    key = hashlib.sha256(f"{session_id}\n{base.resolve()}".encode("utf-8")).hexdigest()[:20]
    return state_dir() / "sessions" / f"{key}.identity.json"


def read_session(session_id: str, base: Path) -> dict | None:
    """Личность только из текущей сессии и пространства."""
    p = session_path(session_id, base)
    if p is None:
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or d.get("v") != SESSION_VERSION:
        return None
    if d.get("session") != session_id or d.get("base") != str(base.resolve()):
        return None
    if not isinstance(d.get("subject"), str) or not d["subject"] or not isinstance(d.get("units"), list):
        return None
    d["units"] = [u for u in d["units"] if isinstance(u, str)]
    d["name"] = clean_name(d.get("name"))
    d["preferences"] = clean_block(d.get("preferences"), PREFERENCES_LIMIT)
    d["profile_path"] = d.get("profile_path") if isinstance(d.get("profile_path"), str) else ""
    d["unit_source"] = d.get("unit_source") if d.get("unit_source") in ("профиль", "about", "указаны") else ""
    d["onboarding"] = d["onboarding"] if isinstance(d.get("onboarding"), dict) else None
    return d


def write_session(session_id: str, base: Path, rec: dict) -> Path | None:
    """Атомарная запись с правами 0600; без session_id личность не сохраняем."""
    p = session_path(session_id, base)
    if p is None:
        return None
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p.parent, 0o700)
    except OSError:
        pass
    rec = dict(rec, v=SESSION_VERSION, session=session_id, base=str(base.resolve()))
    fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp", dir=str(p.parent))   # свой tmp на процесс
    # mkstemp уже создаёт файл с 0600 на POSIX; fchmod отсутствует в Windows Python <= 3.12.
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)
    return p


ZONE_HEADINGS = ("зона", "роль", "подраздел", "направлен", "responsib", "role")
UNIT_RE = r"(?<![\w/]){unit}(?![\w-])"


def _frontmatter(text: str) -> str:
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    return text[3:end] if end > 0 else ""


def units_from_frontmatter(fm: str) -> list[str]:
    """`units: dev, lab` · `units: [dev, lab]` · блок `units:\\n  - dev`."""
    m = re.search(r"^units:[ \t]*(.*)$", fm, re.M)  # не \s: съедает перевод строки и первый «- элемент»
    if not m:
        return []
    inline = m.group(1).strip().strip("[]")
    if inline:
        return [u.strip().strip("`\"' /") for u in inline.split(",") if u.strip()]
    items = []
    for line in fm[m.end():].split("\n")[1:]:  # [0] — хвост строки `units:`
        mm = re.match(r"^\s+-\s*(.+?)\s*$", line)
        if not mm:
            break
        items.append(mm.group(1).strip().strip("`\"' /"))
    return items


def units_in_text(text: str, units_all: list[str]) -> list[str]:
    low = text.lower()
    return [u for u in units_all if re.search(UNIT_RE.format(unit=re.escape(u.lower())), low)]


def units_from_links(text: str, profile: Path, base: Path, units_all: list[str]) -> list[str]:
    """Ссылки из секции ответственности на обзор или README корневого юнита."""
    found = set()
    for target in re.findall(r"(?<!!)\[[^\]]*\]\(([^\s)]+)", text):
        path = target.strip("<>").split("#", 1)[0]
        if not path or ":" in path:
            continue
        try:
            resolved = (profile.parent / path).resolve()
        except (OSError, RuntimeError):
            continue
        for unit in units_all:
            udir = (base / unit).resolve()
            if resolved == udir or (resolved.parent == udir and resolved.name in (*OVERVIEW_FILES, "README.md")):
                found.add(unit)
    return [unit for unit in units_all if unit in found]


def profile_units(base: Path, profile_path: str, units_all: list[str]) -> list[str]:
    """Юниты зоны из профиля: frontmatter `units:` (канон) → имена юнитов в тексте
    секции «Роль/зона» (или первой секции — профиль не по канону). Проза наружу
    не возвращается: в контекст едут только юниты."""
    if not profile_path:
        return []
    p = (base / profile_path).resolve()
    if base not in p.parents:
        raise ValueError(f"профиль {profile_path!r} вне пространства {base}")
    if not p.is_file():
        return []
    try:
        text = p.read_text(encoding="utf-8-sig", errors="replace")  # BOM не должен прятать шапку
    except OSError:
        return []
    fm = _frontmatter(text)
    found = [unit_name(u) for u in units_from_frontmatter(fm)]
    found = list(dict.fromkeys(u for u in found if u in units_all or ("/" in u and unit_dir(base, u))))
    if found or re.search(r"^units:", fm, re.M):
        return found  # поле `units` в шапке — канон, даже пустое: текст профиля не угадывает зону
    sections = re.split(r"^## ", text, flags=re.M)[1:]
    zone_text = ""
    for sec in sections:
        head, _, body = sec.partition("\n")
        if any(k in head.lower() for k in ZONE_HEADINGS):
            zone_text = body
            break
    if not zone_text and sections:
        zone_text = sections[0].partition("\n")[2]
    zone_text = "\n".join(line for line in zone_text.split("\n") if not line.lstrip().startswith(">"))  # примеры — не зона
    found = set(units_in_text(zone_text, units_all))
    found.update(units_from_links(zone_text, p, base, units_all))
    return [u for u in units_all if u in found]


def _goal_sections(text: str) -> str:
    """Цели из goal.md по заголовкам шаблона; стратегия и реестр проектов остаются в файле."""
    matches = list(re.finditer(r"^##\s+(.+)$", text, re.M))
    parts = []
    for i, match in enumerate(matches):
        heading = re.sub(r"^[^\w]+", "", match.group(1)).casefold()
        if not heading.startswith(("цель", "цели", "долгосрочная цель", "goal", "goals", "long-term goal")):
            continue
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        parts.append(text[match.start():end].strip())
    return "\n\n".join(parts)


PLACEHOLDER_RE = re.compile(r"\{[^{}\n]+\}")


_TEMPLATE_GOAL_LINES: set[str] | None = None


def _template_goal_lines() -> set[str]:
    """Строки шаблонов файла целей из поставленного каркаса: подсказка шаблона — не цель клиента."""
    global _TEMPLATE_GOAL_LINES
    if _TEMPLATE_GOAL_LINES is None:
        lines: set[str] = set()
        here = Path(os.path.abspath(__file__)).parent.parent / "skills"
        for templates in (here / "space-scaffold" / "templates", here / "space" / "scaffold" / "templates"):
            for goal in templates.glob("**/цели.md") if templates.is_dir() else ():
                try:
                    lines.update(line.strip() for line in goal.read_text(encoding="utf-8").splitlines() if line.strip())
                except OSError:
                    pass
        _TEMPLATE_GOAL_LINES = lines
    return _TEMPLATE_GOAL_LINES


GOAL_META_RE = re.compile(r"^\s*(?:[-*]\s*)?\*\*(?:Год|Период|Ответственный|Работает на|Срок):\*\*")
TABLE_SEP_RE = re.compile(r"^\s*\|[\s:|-]*$")


def _filled_sections(text: str) -> str:
    """Разделы целей без заготовки шаблона. Строки с плейсхолдером `{…}`, примеры `>` и подсказки
    шаблона выпадают; в строке таблицы — только пустые ячейки-заготовки. Раздел остаётся, если в нём
    есть формулировка цели или заполненный показатель: год, период и ответственный сами по себе — не цель."""
    template = _template_goal_lines()
    kept = []
    for part in re.split(r"(?m)^(?=## )", text):
        lines, content = [], False
        for i, line in enumerate(part.splitlines()):
            stripped = line.strip()
            if i == 0 or stripped.startswith("#"):
                lines.append(line)
                continue
            if stripped.startswith(">"):
                continue
            if stripped.startswith("|"):
                if TABLE_SEP_RE.match(line) or (stripped in template and not PLACEHOLDER_RE.search(line)):
                    lines.append(line)               # шапка и разделитель таблицы — не содержание
                    continue
                cells = [PLACEHOLDER_RE.sub("", c).strip() for c in stripped.strip("|").split("|")]
                if any(cells[:2]):                       # показатель или его значение; один срок — не цель
                    lines.append("| " + " | ".join(cells) + " |")
                    content = True
                continue
            if PLACEHOLDER_RE.search(line) or stripped in template:
                continue
            lines.append(line)
            if stripped and not GOAL_META_RE.match(line):
                content = True
        if content:
            kept.append("\n".join(lines).strip())
    return "\n\n".join(kept)


def _overview_goal_lines(text: str) -> str:
    """Цель и её связь во вводной («Работает на»; у 4.x — «Вклад в цель»); у старых overview — отдельный H2 цели."""
    matches = list(re.finditer(r"^##\s+(.+)$", text, re.M))
    for i, match in enumerate(matches):
        if "цели и метрики успеха" not in match.group(1).casefold():
            continue
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        section = text[match.end():end]
        lines = [line.strip() for line in section.splitlines()
                 if re.match(r"^\s*(?:[-*]\s*)?\*\*(?:Цель|Работает на|Вклад в цель):\*\*", line, re.I)
                 and "{" not in line]
        return "\n".join(lines)
    return _goal_sections(text)


def _root_links(text: str, base: Path, source: Path) -> str:
    """Ссылки из источника цели показываем относительно корня, где агент читает карту."""
    def replace(match: re.Match) -> str:
        target = match.group(2)
        wrapped = target.startswith("<") and target.endswith(">")
        if wrapped:
            target = target[1:-1]
        path, marker, fragment = target.partition("#")
        if not path or path.startswith("/") or ":" in path:
            return match.group(0)
        try:
            resolved = (source.parent / path).resolve()
        except (OSError, RuntimeError):
            return match.group(0)
        if base not in resolved.parents:
            return match.group(0)
        rewritten = f"{resolved.relative_to(base)}{marker}{fragment}"
        return f"[{match.group(1)}](<{rewritten}>)" if wrapped else f"[{match.group(1)}]({rewritten})"

    return re.sub(r"(?<!!)\[([^\]]+)\]\(([^)]+)\)", replace, text)


def _read_workspace_file(base: Path, path: Path) -> str:
    try:
        resolved = path.resolve()
        if base not in resolved.parents or not resolved.is_file():
            return ""
        return resolved.read_text(encoding="utf-8", errors="replace")
    except (OSError, RuntimeError):
        return ""


def unit_dir(base: Path, unit: str) -> Path | None:
    """Папка юнита по относительному пути `sales` или `sales/b2b`; вне дерева,
    через симлинк, в служебных и скрытых папках — нет юнита."""
    parts = [x for x in unit.replace("\\", "/").strip("/").split("/") if x]
    if not parts or any(x in (".", "..") or x.startswith(".") for x in parts):
        return None
    if parts[0] in NODE_EXCLUDED:
        return None
    d = base
    for x in parts:
        d = d / x
        if d.is_symlink() or not d.is_dir():
            return None
    return d


def unit_name(unit: str) -> str:
    return "/".join(x for x in unit.replace("\\", "/").strip("/").split("/") if x)


def goals_context(base: Path, profile_path: str, units: list[str], source: str = "профиль") -> str:
    """Известная часть цепочки: профиль → юниты `units` → их цели. Цели компании
    приходят так же — через `units: [00_company]`, а не по месту профиля.

    Связь с вышестоящей целью приходит строкой «Работает на» из вводной или файла целей;
    по ней агент идёт сам — хук цепочку не разворачивает.
    """
    base = base.resolve()
    parts = []
    if source in ("профиль", "указаны"):
        for unit in dict.fromkeys(unit_name(u) for u in units):
            d = unit_dir(base, unit)
            if d is None:
                continue
            # Цель — в папке стратегии, а без неё — прямо в папке объекта (канон ракурсов).
            for goal in (*(d / s / g for s in STRATEGIC_DIRS for g in GOAL_FILES), *(d / g for g in GOAL_FILES)):
                raw = _read_workspace_file(base, goal)
                if raw:
                    break
            if raw:
                # файл целей, оставшийся шаблоном, за цель не выдаём — цель тогда во вводной
                content = _root_links(_filled_sections(_goal_sections(raw)), base, goal)
                if content:
                    parts.append(f"**{unit}/** — источник `{unit}/{goal.relative_to(d).as_posix()}`:\n\n{content}")
                    continue
            for overview in (d / name for name in OVERVIEW_FILES):
                raw = _read_workspace_file(base, overview)
                if raw:
                    break
            if raw:
                content = _root_links(_overview_goal_lines(raw), base, overview)
                if content:
                    parts.append(f"**{unit}/** — краткая запись из `{unit}/{overview.name}`:\n\n{content}")
    return "## Цели персонального контекста\n\n" + "\n\n".join(parts) if parts else ""


def clean_name(value) -> str:
    """Имя из whoami уходит в контекст агента: одна строка без разметки, не длиннее 120."""
    if not isinstance(value, str):
        return ""
    return re.sub(r"[`*_\[\]<>|\\]", "", " ".join(value.split()))[:120]


def who_line(subject: str, name: str) -> str:
    """Начало заголовка персональной карты: метка и, если известно, имя пользователя."""
    return f"`map_profile: {subject}` — сотрудник **{name}**" if name else f"`map_profile: {subject}` — сотрудник"


def keyboard_line(name: str) -> str:
    """Метки профиля агенту мало — он идёт за именем по
    умолчанию из корневых файлов. Прямая инструкция, кто за клавиатурой и как обращаться."""
    if not name:
        return ""
    return (f"\n\n**За клавиатурой — {name}.** Обращайся к пользователю «{name}»; имя по умолчанию "
            "из других инструкций к этому пользователю не относится.")


def persona_line(subject: str, name: str, profile_path: str, tail: str, preferences: str = "") -> str:
    """Кто пользователь — одной связкой: метка `map_profile`, имя, адрес профиля и хвост про зону.

    Собирается здесь, а не на месте доставки: строку с `map_profile` ищет сама инструкция
    агента (LABEL_BLOCK), и две её сборки — на рабочем месте и на сервере — разъехались бы
    молча. Разное у них только `tail`: локально это «персональная подкарта зоны», на сервере —
    указание на карту, приехавшую тем же вводом."""
    return (f"{who_line(subject, name)}, профиль `{profile_path or '—'}` — {tail}"
            f"{keyboard_line(name)}{preferences_line(preferences)}")


PREFERENCES_LIMIT = 2000
RULES_FILE = ".svaib/rules.md"
RULES_LIMIT = 6000


def clean_block(value, limit: int) -> str:
    """Многострочный текст владельца или пользователя для контекста агента: без заголовков
    markdown (не ломают разделы карты), без пустых серий, не длиннее limit."""
    if not isinstance(value, str):
        return ""
    lines = [re.sub(r"^\s{0,3}#{1,6}\s+", "", l.rstrip()) for l in value.replace("\r", "").split("\n")]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return text if len(text) <= limit else text[:limit].rstrip() + " …"


def preferences_line(prefs: str) -> str:
    """Как работать с человеком — поле `preferences` в MCP.
    Там только отличия от умолчаний; поля нет или пусто — строки нет, действует канон."""
    if not prefs:
        return ""
    return ("\n\n**Как работать с пользователем** — его настройки в svaib. Порядок приоритета — в `AGENTS.md`, "
            "раздел «Что дополняет эту инструкцию»:\n\n" + prefs)


# Профиль подаётся разделами, которые задаёт шаблон профиля, — целиком; прочие разделы файла
# (журналы, задачи, заметки) только называются. Источник списка — H2 шаблона в PROFILE_SPEC_SOURCE,
# «<путь>@<коммит>»: тест `test_profile_sections_match_template` сверяет список с шаблоном,
# гейт 7.7г сборщика — коммит с историей шаблона. Сменился шаблон — сверь список и обнови коммит.
PROFILE_SPEC_SOURCE = "product/plugin/skills/space/scaffold/templates/aspects/00_команда/имя-фамилия.md@9a5d0026"
PROFILE_SECTIONS = ("Кто я", "Роль и зона ответственности", "Ценности и смыслы", "Цели и видение",
                    "Зачем мне эта работа", "Как думаю и работаю", "Контекст")
PROFILE_LIMIT = 8000
PROFILE_EXAMPLE_RE = re.compile(r"^\s*>\s*(\*\*)?Пример", re.I)
PROFILE_PLACEHOLDER_RE = re.compile(r"^\s*\{[^{}]*\}\s*$")


def _plain_head(head: str) -> str:
    return re.sub(r"^[^\wА-Яа-яЁё]+", "", head).strip()


def _head_words(head: str) -> set:
    return set(re.findall(r"[a-zа-я0-9]+", head.lower().replace("ё", "е")))


def profile_section(head: str):
    """Раздел шаблона, которому отвечает заголовок профиля: все слова заголовка шаблона есть
    в заголовке профиля — эмодзи и вставки («Как я думаю и работаю») не мешают."""
    words = _head_words(head)
    return next((s for s in PROFILE_SECTIONS if _head_words(s) <= words), None)


def _profile_body(base: Path, p: Path, body: str) -> str:
    """Тело раздела без примеров и заглушек шаблона; H3 — жирной строкой, ссылки — от корня."""
    out, in_example = [], False
    for line in body.split("\n"):
        if PROFILE_EXAMPLE_RE.match(line):
            in_example = True
            continue
        if in_example and line.lstrip().startswith(">"):
            continue
        in_example = False
        if line.strip() == "---" or PROFILE_PLACEHOLDER_RE.match(line):
            continue
        out.append(re.sub(r"^\s{0,3}#{3,6}\s+(.+?)\s*$", r"**\1**", line))
    text = "\n".join(out)
    return re.sub(r"\]\((?!https?:|#|/)([^)\s#]+)(#[^)\s]*)?\)",
                  lambda m: f"]({_root_rel(base, p.parent / m.group(1))}{m.group(2) or ''})", text).strip()


def _root_rel(base: Path, target: Path) -> str:
    """Ссылка профиля — от корня пространства: в контексте агента у неё нет папки-основы."""
    try:
        return os.path.relpath(target.resolve(), base).replace(os.sep, "/")
    except ValueError:
        return str(target)


def profile_excerpt(base: Path, profile_path: str) -> str:
    """Профиль для контекста: разделы шаблона (`PROFILE_SECTIONS`) целиком, в порядке файла;
    прочие разделы — только по названию. Профиля нет, он вне пространства или разделов
    шаблона в нём нет — пусто."""
    if not profile_path:
        return ""
    base = base.resolve()
    p = (base / profile_path).resolve()
    if base not in p.parents or not p.is_file():
        return ""
    try:
        text = p.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")
    except OSError:
        return ""
    if _frontmatter(text):
        text = text[text.find("\n---", 3) + 4:]
    taken, seen, rest = [], set(), []
    for sec in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, body = sec.partition("\n")
        plain = _plain_head(head)
        spec = profile_section(plain)
        if spec and spec not in seen:
            seen.add(spec)
            body = _profile_body(base, p, body)
            if body:
                taken.append(f"**{plain}**\n\n{body}")
        else:
            rest.append(plain)
    if not taken:
        return ""
    excerpt = clean_block("\n\n".join(taken), PROFILE_LIMIT)
    tail = ""
    if excerpt.endswith(" …"):
        tail = "\n\nПрофиль обрезан — полный текст в файле."
    elif rest:
        tail = f"\n\nДругие разделы файла: {' · '.join(rest)}. Они не подаются в контекст; при необходимости читай файл."
    return f"\n\n**Профиль сотрудника** — `{profile_path}`:\n\n{excerpt}{tail}"


# Одна строка контекста хука: Claude Code больше 10 000 знаков не подаёт — кладёт в файл и даёт
# модели превью на 2 000; Codex по умолчанию режет на 2 500 токенов (поднято `additionalContextLimit`
# в hooks.json). Запас — под подсказку онбординга, которую добавляет хук.
CONTEXT_LIMIT = 9000
NODE_SECTION_RE = re.compile(r"\n+## Карта узла\n\n\*\*(.+?)/\*\*.*?(?=\n## |\Z)", re.S)


def fit_context(text: str, limit: int = CONTEXT_LIMIT) -> tuple[str, list[str]]:
    """Текст карты в лимит одной строки контекста. Первыми снимаются подкарты узлов зоны, с конца:
    они придут сами при первом обращении к узлу. Не хватило — обрезка с пометкой.
    Возвращает текст и снятые узлы — их не помечают доставленными."""
    dropped: list[str] = []
    while len(text) > limit:
        found = list(NODE_SECTION_RE.finditer(text))
        if not found:
            break
        m = found[-1]
        dropped.insert(0, m.group(1))
        text = text[:m.start()] + text[m.end():]
    if dropped:
        text += ("\n\nПодкарты " + " · ".join(f"`{u}/`" for u in dropped)
                 + " не вошли в лимит контекста — придут при первом обращении к узлу.")
    if len(text) > limit:
        text = text[:limit - 120].rstrip() + "\n\n… контекст обрезан лимитом — остальное читай в файлах."
    return text, dropped


def space_rules(base: Path) -> str:
    """Правила работы агента в этом пространстве — `.svaib/rules.md`,
    пишет владелец. Подаются после карты; файла нет — раздела нет. Заголовки файла снимаются."""
    fp = base / RULES_FILE
    try:   # битая кодировка или нечитаемый файл — раздела нет, карта не должна пропасть из-за него
        text = fp.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    fm = re.match(r"^---\n.*?\n---\n", text, re.S)
    body = text[fm.end():] if fm else text
    body = re.sub(r"^\s*# [^\n]*\n", "", body.lstrip("\n"), count=1)
    body = clean_block(body, RULES_LIMIT)
    if not body:
        return ""
    return (f"## Правила компании для агента (`{RULES_FILE}`)\n\nПорядок приоритета — в `AGENTS.md`, раздел "
            "«Что дополняет эту инструкцию».\n\n" + body)


def tool_payload(raw):
    """Ответ MCP-ручки, как его отдаёт PostToolUse: строка JSON, content-блоки или объект
    результата (`structuredContent` старше `content`). `structuredContent` берётся и у отказа:
    `onboarding-conflict` несёт в нём текущий объект. Отказ без него (`isError`) — None."""
    data = json.loads(raw) if isinstance(raw, str) else raw
    if isinstance(data, dict) and "structuredContent" in data:
        return data["structuredContent"]
    if isinstance(data, dict) and data.get("isError"):
        return None
    if isinstance(data, dict) and isinstance(data.get("content"), list):
        data = data["content"]
    if isinstance(data, list):  # content-блоки MCP
        for block in data:
            if isinstance(block, dict) and block.get("type") == "text":
                try:
                    return json.loads(block["text"])
                except (ValueError, KeyError, TypeError):
                    continue
        return None
    return data


def parse_whoami(raw) -> dict:
    """Ответ whoami как его отдаёт PostToolUse (строка JSON) или объект."""
    data = tool_payload(raw)
    if not isinstance(data, dict) or not data.get("subject_id"):
        raise ValueError("в ответе whoami нет subject_id")
    for key in ("account_id", "company_id"):
        if data.get(key) is not None and not isinstance(data[key], str):
            raise ValueError(f"в ответе whoami некорректное поле {key}")
    tenant = str(data.get("tenant_id") or "")
    company = data.get("company_id") or ""
    if tenant and company and tenant != company:
        raise ValueError("в ответе whoami company_id не совпадает с tenant_id")
    ws = data.get("workspace")
    if ws is not None and not isinstance(ws, dict):
        raise ValueError("в ответе whoami некорректное поле workspace")
    return {"subject": str(data["subject_id"]), "name": clean_name(data.get("display_name")),
            "preferences": clean_block(data.get("preferences"), PREFERENCES_LIMIT),
            "tenant": tenant or company, "company_id": company,
            "account_id": data.get("account_id") or "",
            "role": str(data.get("role") or ""), "about": str(data.get("about") or ""),
            "profile_path": str((ws or {}).get("profile_path") or ""),
            "onboarding": data["onboarding"] if isinstance(data.get("onboarding"), dict) else None}


def update_me_fields(raw) -> dict:
    try:
        data = tool_payload(raw)
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    fields = {}
    if isinstance(data.get("onboarding"), dict):
        fields["onboarding"] = data["onboarding"]
    if "preferences" in data and (data["preferences"] is None or isinstance(data["preferences"], str)):
        fields["preferences"] = clean_block(data["preferences"] or "", PREFERENCES_LIMIT)
    return fields


def apply_update_me(base: Path, session_id: str, raw) -> bool:
    """После `update_me` обновить поля личности в текущей сессии."""
    fields = update_me_fields(raw)
    rec = read_session(session_id, base) if fields else None
    if not rec:
        return False
    return write_session(session_id, base, dict(rec, **fields)) is not None


# ---------------------------------------------------------------------------
# Онбординг пользователя под строкой «За клавиатурой»: «два и два» — два последних
# пройденных и два следующих этапа. План = каталог этапов плагина × личное человека ×
# отметки (dev/it-onboarding/_plan.md, «Архитектура статусов»); тот же расчёт ведёт скилл
# `onboarding`. Каталог — производный от таблиц методологии, его кладёт сборка рядом со
# скиллом (как спецификации `space-scaffold` для inject_file_spec.py); без поставки блока нет.
# ---------------------------------------------------------------------------

STAGES_PATH = (Path(os.path.abspath(__file__)).parent.parent / "skills" / "onboarding" / "references"
               / "stages.json")
STATE_NOTES = {"waiting": "жду", "deferred": "отложен", "unverified": "не удалось проверить"}


def load_stages() -> list | None:
    try:
        d = json.loads(STAGES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d.get("stages") if isinstance(d, dict) and isinstance(d.get("stages"), list) else None


def onboarding_near(stages: list, ob: dict, role: str) -> tuple[list, list]:
    """«Два и два»: ([(этап, id зачёта)] — два последних пройденных по `at`, [этап] — два следующих).
    Применим: `track=user`, `active`, `audiences` пуст или содержит `audience`, этап базовый или
    выбран в `tools`. Пройден: `done` на своём id, а без своей отметки — на предшественнике из
    `replaces` (зачёт — по самому позднему). Следующие — по `order` из применимых непройденных, не `skip`, с пройденными `requires`.
    Незнакомые id отметок не участвуют."""
    marks = ob.get("marks") if isinstance(ob.get("marks"), dict) else {}
    tools = ob.get("tools") if isinstance(ob.get("tools"), list) else []
    audience = ob.get("audience") if isinstance(ob.get("audience"), str) and ob.get("audience") \
        else ("ceo" if role == "owner" else "employee")
    catalog = {s["id"]: s for s in stages if isinstance(s, dict) and isinstance(s.get("id"), str)}

    def done_by(sid: str):
        own = marks.get(sid)
        if isinstance(own, dict):            # явная отметка важнее наследования
            return (own, sid) if own.get("state") == "done" else None
        best = None                          # из пройденных предшественников — самый поздний по `at`
        for r in (catalog.get(sid) or {}).get("replaces") or []:
            m = marks.get(r)
            if isinstance(m, dict) and m.get("state") == "done" \
                    and (best is None or str(m.get("at") or "") > str(best[0].get("at") or "")):
                best = (m, r)
        return best

    def applicable(s: dict) -> bool:
        aud = s.get("audiences") or []
        return (s.get("track") == "user" and s.get("active") is True and (not aud or audience in aud)
                and (s.get("kind") == "base" or s["id"] in tools))

    mine = sorted((s for s in catalog.values() if applicable(s)),
                  key=lambda s: s["order"] if isinstance(s.get("order"), int) else 10 ** 9)
    done, nxt = [], []
    for s in mine:
        hit = done_by(s["id"])
        if hit:
            done.append((str(hit[0].get("at") or ""), s, hit[1]))
        elif not (isinstance(marks.get(s["id"]), dict) and marks[s["id"]].get("state") == "skip") \
                and all(done_by(r) for r in s.get("requires") or []):
            nxt.append(s)
    done.sort(key=lambda d: d[0])
    return [(s, src) for _, s, src in done[-2:]], nxt[:2]


def onboarding_block(rec: dict) -> str:
    """Блок онбординга под строкой «За клавиатурой». Нет `onboarding` в кэше, каталога или этапов
    к показу, любой сбой — пусто: карта приходит и без блока."""
    try:
        ob = rec.get("onboarding")
        stages = load_stages() if isinstance(ob, dict) else None
        if not stages:
            return ""
        done, nxt = onboarding_near(stages, ob, rec.get("role", ""))
        # The initial four groups finish with real work before general catalog
        # follow-ons. This is a view of existing marks, never a second status.
        initial = ("user.connect", "user.space", "user.profile", "user.zone", "user.first-work")
        catalog = {s.get("id"): s for s in stages if isinstance(s, dict)}
        marks = ob.get("marks") if isinstance(ob.get("marks"), dict) else {}
        if all(sid in catalog for sid in initial) and any(
                not isinstance(marks.get(sid), dict) or marks[sid].get("state") != "done"
                for sid in initial):
            priority = {sid: -100 + i for i, sid in enumerate(initial)}
            ordered = [dict(s, order=priority.get(s.get("id"), s.get("order"))) for s in stages]
            _, candidates = onboarding_near(ordered, ob, rec.get("role", ""))
            nxt = [s for s in candidates if s["id"] in priority][:1]

        if not done and not nxt:
            return ""
        marks = ob.get("marks") if isinstance(ob.get("marks"), dict) else {}

        def title(s: dict) -> str:
            return f"«{clean_name(s.get('title')) or s['id']}»"

        def todo(s: dict) -> str:
            m = marks.get(s["id"]) if isinstance(marks.get(s["id"]), dict) else {}
            note = STATE_NOTES.get(m.get("state"), "")
            if note and m.get("state") == "waiting" and clean_name(m.get("actor")):
                note += ": " + clean_name(m.get("actor"))
            return title(s) + (f" ({note})" if note else "")

        lines = ["\n\n**Онбординг пользователя:**"]
        if all(sid in catalog for sid in initial):
            initial_done = all(isinstance(marks.get(sid), dict) and marks[sid].get("state") == "done"
                               for sid in initial)
            lines.append("- начальные этапы: " + ("завершены" if initial_done else "не завершены"))
        if done:
            lines.append("- пройдено: " + ", ".join(
                title(s) + (f" (зачтён по `{src}`)" if src != s["id"] else "") for s, src in done))
        if nxt:
            lines.append("- дальше: " + "; ".join(todo(s) for s in nxt))
        lines.append("- здесь показана часть этапов; отсутствие этапа в списке не означает, что отметки нет")
        lines.append("- весь путь — скилл `onboarding`")
        return "\n".join(lines)
    except Exception:  # noqa: BLE001 — блок онбординга не имеет права уронить карту
        return ""


def zone_units(base: Path, who: dict, units_override: list[str] | None = None) -> tuple[list[str], str]:
    """Юниты зоны пользователя и откуда они: `units` профиля, затем `about`, либо указанные."""
    base = base.resolve()
    units_all = [u.name for u in subdirs(base) if u.name not in NODE_EXCLUDED]
    units = profile_units(base, who.get("profile_path", ""), units_all)
    source = "профиль"
    if not units and who.get("about"):
        units = units_in_text(who["about"], units_all)
        source = "about"
    if units_override:
        units = [unit_name(u.strip()) for u in units_override if u.strip()]
        source = "указаны"
    return list(dict.fromkeys(u for u in units if u in units_all or unit_dir(base, u))), source


def session_record(who: dict, units: list[str], source: str) -> dict:
    return {"subject": who["subject"], "name": who.get("name", ""), "preferences": who.get("preferences", ""),
            "tenant": who.get("tenant", ""), "role": who.get("role", ""),
            "company_id": who.get("company_id", ""), "account_id": who.get("account_id", ""),
            "profile_path": who.get("profile_path", ""), "units": units, "unit_source": source,
            "onboarding": who.get("onboarding")}


def personalize(base: Path, who: dict, units_override: list[str] | None = None,
                personal: bool = True) -> tuple[str, dict]:
    """После whoami: юниты зоны и подкарты; возвращает текст и запись сессии.
    `personal=False` — профиль и цели подают отдельные команды хука (лимит одной строки контекста)."""
    base = base.resolve()
    units_all = [u.name for u in subdirs(base) if u.name not in NODE_EXCLUDED]
    units, source = zone_units(base, who, units_override)
    rec = session_record(who, units, source)
    lines = [f"{who_line(who['subject'], who.get('name', ''))}, профиль "
             f"`{who.get('profile_path') or '—'}` — персональная подкарта зоны этой сессии."
             f"{keyboard_line(who.get('name', ''))}{onboarding_block(rec)}"
             f"{preferences_line(who.get('preferences', ''))}"
             f"{profile_excerpt(base, who.get('profile_path', '')) if personal else ''}"]
    if units:
        lines.append(f"\n**Объекты управления зоны** ({source}): " + " · ".join(f"`{u}/`" for u in units))
        goals = goals_context(base, who.get("profile_path", ""), units, source) if personal else ""
        if goals:
            lines.append("\n" + goals)
        for u in units:
            lines.append("\n" + node_map(base / u, base))
    else:
        lines.append("\nОбъекты управления зоны не выведены ни из профиля, ни из `about`. Персональной подкарты нет: "
                     "работай по общей карте — подкарта узла приходит при первом обращении к его файлам "
                     f"(папки верхнего уровня: {', '.join(units_all)}). Точный источник зоны — поле "
                     "`units:` в шапке профиля.")
    return "\n".join(lines), rec


def emit_text(base: Path, focus: list[str] | None = None, no_model: bool = False,
              no_skills: bool = False, date: str | None = None) -> str:
    """карта как текст, репозиторий не трогается. Корень (+ подкарты зоны) (+ реестр
    скиллов). Рецепт «подкарта по требованию» — только вместе со стабильным блоком:
    при --no-model он уже в корневом AGENTS.md.

    `date` — из какого состояния дерева собрана карта. По умолчанию сегодняшняя:
    на рабочем месте дерево и есть текущее. Серверный ход передаёт дату поколения
    снимка — иначе карта протухает раз в сутки на ровном месте, а префикс
    системного промпта пересчитывается вместе с ней (решение 22.09)."""
    base = base.resolve()
    date = date or datetime.date.today().isoformat()
    units = [u for u in subdirs(base) if u.name not in NODE_EXCLUDED]
    names = {u.name for u in units}
    focus = list(dict.fromkeys(unit_name(f) for f in (focus or []) if f))
    present = [f for f in focus if f in names or ("/" in f and unit_dir(base, f))]
    zone_maps = [node_map(base / f, base) for f in present]
    missing = [f for f in focus if f not in present]
    root_named = [f for f in md_files(base) if f.name not in ("CLAUDE.md", "AGENTS.md")][:8]
    listed = len(root_named) + sum(count_addresses(z) for z in zone_maps)
    parts = [root_map(base, date, coverage=coverage_line(base, units, listed), emit=True,
                      model=not no_model)]
    if routes_enabled():   # README корня — вместе с корневой картой
        rr = node_routes(base, base)
        if rr:
            parts.append(rr.replace("**Маршруты узла** (из README", "**Маршруты пространства** (из README корня", 1))
    if not no_model:
        tool = Path(__file__).resolve()
        tool_s = tool.relative_to(base).as_posix() if base in tool.parents else tool.as_posix()
        parts.append(ON_DEMAND_BLOCK.format(tool=tool_s, base=base.as_posix()))
        if scout_enabled():   # тот же флаг, что у --print-model — единый источник
            parts.append(SCOUT_BLOCK)
    if zone_maps:
        zone = " · ".join(f"`{f}/`" for f in present)
        parts.append(f"**Зона ответственности сотрудника** — {zone}. Подробные карты этих "
                     "объектов управления — ниже. Если вопрос относится к зоне, бери адрес отсюда.")
        parts.extend(zone_maps)
    if missing:
        parts.append("Объекты управления зоны, которых нет в дереве (подкарты не собраны): "
                     + ", ".join(f"`{m}/`" for m in missing))
    reg = None if no_skills else skills_registry(base)
    if reg:
        parts.append(reg)
    return "\n\n".join(parts)


def emit_node_text(base: Path, node: str) -> str:
    base = base.resolve()
    u = (base / node.strip().strip("/")).resolve()
    if base not in u.parents or not u.is_dir():
        raise ValueError(f"узел {node!r} не найден в {base}")
    return node_map(u, base)



# ---------------------------------------------------------------------------- CLI (прод-режимы)

def add_prod_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--base", required=True)
    ap.add_argument("--emit", action="store_true",
                    help="напечатать карту в stdout — корень (+ подкарты --focus, реестр "
                         "скиллов); в файлы ничего не пишется, --out не нужен")
    ap.add_argument("--emit-node", default="",
                    help="напечатать подкарту одного узла (путь от корня) и выйти")
    ap.add_argument("--no-skills", action="store_true",
                    help="--emit без реестра скиллов (Claude Code и так показывает скиллы в "
                         "системном промпте; для Codex/Cursor реестр оставлять)")
    ap.add_argument("--no-model", action="store_true",
                    help="--emit без стабильного блока (модель пространства, как ходить): он "
                         "живёт в корневом AGENTS.md и приходит каждый ход")
    ap.add_argument("--cache-json", action="store_true",
                    help="напечатать личность текущей сессии для --base (JSON, {} если нет)")
    ap.add_argument("--session-id", default="", help="--cache-json: ID сессии")
    ap.add_argument("--print-model", action="store_true",
                    help="напечатать стабильный блок корневого файла (единый источник текста)")
    ap.add_argument("--write-model", action="store_true",
                    help="подготовить раздел карты в AGENTS.md шаблона или новой миграции (--base)")
    ap.add_argument("--personalize", action="store_true",
                    help="после whoami — подкарты зоны по профилю")
    ap.add_argument("--whoami-file", default="",
                    help="--personalize: файл с ответом whoami (JSON); `-` — stdin. Не через shell-аргументы")
    ap.add_argument("--subject", default="", help="--personalize без файла: subject_id из whoami")
    ap.add_argument("--profile", default="", help="--personalize без файла: profile_path из whoami")
    ap.add_argument("--units", default="", help="--personalize: юниты зоны через запятую (переопределяет)")


def run_prod(args) -> bool:
    """Выполнить прод-режим, если он запрошен. True — обработано."""
    src = Path(args.base).expanduser()
    focus = [f.strip().rstrip("/") for f in getattr(args, "focus", "").split(",") if f.strip()]
    # --- прод-режимы: ничего не пишут в пространство ---
    try:
        if args.cache_json:
            print(json.dumps(read_session(args.session_id, src) or {}, ensure_ascii=False))
            return True
        if args.print_model:
            # Без HTML-комментария-маркера: наличие блока в CLAUDE.md/AGENTS.md
            # хук узнаёт по заголовку раздела — «## Карта пространства» / «## Space Map» — а не по метке в тексте.
            print(model_text())
            return True
        if args.write_model:
            print("\n".join(write_model(src.resolve())))
            return True
        if args.personalize:
            if args.whoami_file:
                raw = sys.stdin.read() if args.whoami_file == "-" else Path(args.whoami_file).read_text(encoding="utf-8")
                who = parse_whoami(raw)
            elif args.subject:
                who = {"subject": args.subject, "profile_path": args.profile, "tenant": "", "role": "", "about": ""}
            else:
                raise SystemExit("space_map: " + "--personalize требует --whoami-file (JSON ответа whoami) или --subject/--profile")
            units = [u for u in args.units.split(",") if u.strip()] or None
            text, _ = personalize(src, who, units)
            print(text)
            return True
        if args.emit_node:
            print(emit_node_text(src, args.emit_node))
            return True
        if args.emit:
            print(emit_text(src, focus, no_model=args.no_model, no_skills=args.no_skills))
            return True
    except (ValueError, OSError) as e:
        print(f"space_map: {e}", file=sys.stderr)
        sys.exit(2)

    return False


def main():
    ap = argparse.ArgumentParser()
    add_prod_args(ap)
    ap.add_argument("--focus", default="", help="--emit: юниты зоны через запятую — их подкарты инлайн")
    args = ap.parse_args()
    if not run_prod(args):
        ap.error("укажи режим: --emit, --emit-node, --personalize, --print-model, --write-model или --cache-json")


if __name__ == "__main__":
    main()
