---
title: "AI System Files — конфигурационные файлы для AI-ассистентов (CLAUDE.md, AGENTS.md, soul.md и др.)"
source: "https://agents.md/"
source_type: article
status: processed
added: 2026-02-28
updated: 2026-09-27
review_by: 2026-09-19
tags: [claude-md, agents-md, dotfiles, ai-config, soul-md, memory, context-engineering, imports, hooks, codex, claude-5]
publish: false
---

# AI System Files

## Кратко

Конфигурационные файлы, определяющие поведение AI coding-ассистентов в проектах. Две оси: **инструкции** (CLAUDE.md, AGENTS.md, GEMINI.md — "как работать с этим проектом") и **персона/память** (soul.md, identity.md, memory.md — "кто ты и что помнишь"). AGENTS.md движется к кросс-платформенному стандарту через AAIF (Linux Foundation). Все инструменты сходятся на Markdown как формате и иерархической загрузке по директориям.

Исследование проведено мультимодельно: Gemini Deep Research + Claude Research (Compass) + GPT Deep Research (февраль 2026). Ниже — синтез подтверждённых фактов.

---

## Карта файлов: кто что читает

| Инструмент | Основной файл | Формат | Импорты | Иерархия |
|---|---|---|---|---|
| **Claude Code** | `CLAUDE.md`, `.claude/rules/*.md` | Markdown | `@path` (до 5 хопов) | cwd → корень; поддиректории — lazy load |
| **OpenAI Codex** | `AGENTS.md`, `AGENTS.override.md` | Markdown + TOML (config) | Fallback-имена в конфиге | Корень → cwd; override замещает |
| **Gemini CLI** | `GEMINI.md` | Markdown + JSON (config) | `@file.md`; имя файла настраивается | Global → workspace → JIT |
| **Cursor** | `.cursor/rules/*.mdc` (legacy: `.cursorrules`) | MD + YAML frontmatter | Множество файлов + globs | Global settings + проектные правила |
| **Windsurf** | `.windsurf/rules/*.md` | Markdown | 4 режима активации | Workspace + поддиректории + до git root |
| **GitHub Copilot** | `.github/copilot-instructions.md` | MD + YAML frontmatter | `applyTo` globs | Repo + org level |
| **Junie** | `.junie/guidelines.md` | Markdown | Нет (один файл) | Только корень |
| **Aider** | `.aider.conf.yml` + `CONVENTIONS.md` | YAML + MD | `read:` ключ в конфиге | Global + проект |
| **Cline** | `.clinerules` или `.clinerules/` | Markdown | Директория + conditional rules | Global → workspace |
| **RooCode** | `.roo/rules/` + `.roomodes` | MD + YAML/JSON | Режимы + skills | Mode-specific → agent rules → general |
| **Amp** | `AGENTS.md` | MD + YAML frontmatter | `@path` с glob-паттернами | cwd → $HOME; поддиректории — lazy |
| **Devin** | `AGENTS.md` + web Knowledge | Markdown | Авто-импорт из других форматов | Trigger-based retrieval |
| **Factory** | `AGENTS.md` + `.factory/droids/` | MD + YAML frontmatter | Множество в дереве | Ближе к файлу → выше приоритет |

### Кросс-чтение: кто читает чужие файлы

| Инструмент | AGENTS.md | CLAUDE.md | GEMINI.md |
|---|---|---|---|
| GitHub Copilot | да | да | да |
| Amp | да | да (fallback) | — |
| Devin | да | да (авто-импорт) | — |
| Gemini CLI | да (через настройку) | настраивается | да |
| Codex | да | через fallback-имена | — |
| Cursor | да | — | — |
| Claude Code | да, с v2.1.277 (при отсутствии `CLAUDE.md`) | да | — |

Claude Code долго был единственным крупным инструментом, не читавшим AGENTS.md нативно. С v2.1.277 читает — но только когда в рабочем каталоге и выше нет ни одного `CLAUDE.md`; при наличии `CLAUDE.md` побеждает он, и `AGENTS.md` подключается импортом. Из папок, подключённых через `--add-dir`, `AGENTS.md` не грузится вовсе (сверено с [докой Memory](https://code.claude.com/docs/en/memory) 20.09.2026).

### Три модели загрузки контекста

1. **Иерархия по директориям** — cwd → родители → поддеревья по необходимости
2. **Разделение global / project / local** (local не в git)
3. **Модульность** через директории правил и/или @imports

---

## Импорты и автозагрузка: Claude Code vs Codex

Частая ошибка — перенести Claude-модель `@import` на Codex. Механики разные (field-tested 2026-06).

**Claude Code — `@path` реально импортирует.** `@file.md` в `CLAUDE.md` инлайнит содержимое в контекст при старте: относит./абсолют./`~`-пути, рекурсивно до 5 хопов, путь в backtick'ах не импортируется, парсер пропускает code-блоки, первый внешний импорт → диалог подтверждения. Цепочка `CLAUDE.md` собирается по иерархии папок (вложенные — lazy).

❗️ **Разворачивается только `CLAUDE.md` из cwd.** Для файлов выше по дереву тело грузится, а строки `@path` внутри него **молча игнорируются** ([issue #79046](https://github.com/anthropics/claude-code/issues/79046), закрыт как not planned — это поведение, а не баг). Замер 20.09.2026 на 2.1.278: запуск из подпапки пространства — канон из корневого `CLAUDE.md` не доехал; та же картина для папки, подключённой через `--add-dir`. Последствие шире, чем кажется: репозиторий, где общий канон вынесен в `AGENTS.md` и подключён импортом, теряет его в каждой сессии, открытой не в корне. Для `--add-dir` дополнительно: `CLAUDE.md` такой папки грузится при `CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD=1`, а её `AGENTS.md` не грузится вовсе. Что из этого следует для доставки правил — [../skills/rule-enforcement.md](../skills/rule-enforcement.md).

**Codex — `@import` нет.** `@file.md` в `AGENTS.md` = просто текст, не разворачивается (запрос codex#17401 открыт, не реализован). Вместо этого Codex **конкатенирует цепочку `AGENTS.md` от git-root вниз до cwd**: ≤1 файл на папку, ближе к cwd перебивает; глобальный `~/.codex/` первым; `AGENTS.override.md` бьёт обычный; стоп на 32 KiB (`project_doc_max_bytes`); fallback-имена через `project_doc_fallback_filenames`.

**Ловушка.** Codex **не грузит `AGENTS.md` ниже cwd** (вложенные — issues codex#12115, codex#13288). В IDE чат стартует от корня воркспейса → папочный `AGENTS.md` глубоко открытого файла в контекст не попадёт. Открытая вкладка ≠ загруженный AGENTS. Аудит загрузки: `codex -c log_dir=./.codex-log` → `codex-tui.log`.

**Как заставить агента прочитать README/инструкцию папки.** Текстовая инструкция — мягко (агент может проигнорировать). Механически: Claude — `@README.md` в `CLAUDE.md`; Codex — самодостаточный `AGENTS.md` либо явное правило чтения. Жёстко в обоих — **хук**: Claude `SessionStart`/`UserPromptSubmit` инжектят `additionalContext` в контекст (JSON `hookSpecificOutput.additionalContext` или stdout); Codex-сторона требует проверки.

За актуальной механикой — офиц. доки: [Claude Code — Memory/imports](https://code.claude.com/docs/en/memory), [Claude Code — Hooks](https://code.claude.com/docs/en/hooks), [Codex — AGENTS.md](https://developers.openai.com/codex/guides/agents-md).

---

## Паттерн «Персона» (Soul / Identity)

### OpenClaw: трёхслойная архитектура

| Файл | Назначение |
|---|---|
| **SOUL.md** | Ядро личности: ценности, границы, тон. Секции: Core Truths, Boundaries, Vibe, Continuity |
| **IDENTITY.md** | Метаданные: имя, аватар, тема |
| **USER.md** | Контекст пользователя: имя, таймзона, предпочтения |
| **MEMORY.md** | Накопленные факты и паттерны |

Разделение «кто агент» (Soul) от «что агент делает» (инструкции) — архитектурный паттерн, не косметика. Позволяет ревьюить изменения в «душе» отдельно от «памяти» и ограничивать загрузку конфиденциального.

### souls.directory

Открытый каталог SOUL.md-шаблонов (~81+ персон в 8 категориях). Автор: David Dias. Примеры: Surgical Coder, Socratic Mentor, Security Auditor. API: `curl https://souls.directory/api/souls/{slug}.md`.

### Закрытые экосистемы

Ни одна mainstream-платформа не достигает уровня разделения OpenClaw:
- **ChatGPT Custom GPTs** — всё в одном поле Instructions (~8K символов)
- **Claude Projects** — три слоя (Profile, Project Instructions, Styles), но без формального разделения identity/instructions
- **Character.AI** — одно поле definition (3 200 символов)

---

## Стандартизация

### AAIF (Agentic AI Foundation)

Учреждена 9 декабря 2025 под Linux Foundation. Основатели: Anthropic, Block, OpenAI. Platinum-участники: AWS, Bloomberg, Cloudflare, Google, Microsoft. Три якорных проекта: **MCP**, **AGENTS.md**, **goose**.

### AGENTS.md как стандарт

Наиболее широко принятый формат. Формат: plain Markdown, без обязательной схемы. Рекомендуемые секции: Project Overview, Build & Test, Code Style, Architecture, Testing, Git Workflows. Поддерживается большинством инструментов (Codex, Cursor, Gemini CLI, Amp, Factory, Devin, RooCode, Windsurf, Copilot, Junie).

### Инструменты синхронизации

Для решения проблемы фрагментации (каждый инструмент — свой файл) появились:
- **block/ai-rules** — управление конфигами для 11 агентов из одного источника
- **dotagent** — парсер/конвертер для 12+ форматов
- **ruler** — дистрибуция правил в 30+ агентов

---

## Best Practices и Anti-patterns

### Эффективность context files (исследование ETH Zurich)

Исследование "Do Context Files Help?" (ETH Zurich, arxiv 2602.11988) на задачах SWE-bench:

| Сценарий | Resolve rate | Стоимость |
|---|---|---|
| Без context file | baseline | baseline |
| Developer-written | **+4%** | +20% |
| LLM-generated (/init) | **-3%** | +20% |

LLM-generated файлы дублируют то, что агент и так найдёт через rg и package.json — чистый overhead. **Исключение:** когда в репозитории нет документации (.md, docs/, примеры удалены), auto-generated файлы дают +2.7% и обгоняют developer-written — потому что заполняют пробел, а не дублируют.

Инструкции при этом работают: агенты упоминают `uv` 1.6 раза/задачу когда он в context file vs <0.01 без. Проблема не в инструкциях, а в их количестве и качестве.

### Что работает

| Принцип | Детали |
|---|---|
| **Реактивный подход** | Добавляй правило только когда агент ошибается. Не делает ошибку — не пиши правило (ETH Zurich, @nobilix) |
| **Краткость** | ~150 строк для надёжного выполнения. Instruction budget общий: system prompt инструмента + context file + задача. Каждая строка конкурирует за внимание |
| **Условные правила** | «если делаешь X — используй Y» вместо «всегда используй Y». Снижает noise для нерелевантных задач |
| **Модульность** | Дробить на маленькие файлы с условной активацией (globs, режимы). Progressive disclosure: инструкции только для части кодовой базы, в которой агент работает |
| **Бизнес-контекст > структура** | Писать про что проект, текущую стадию, нестандартные требования — не описание файловой структуры |
| **Compiler/linter > текст** | Если правило можно выразить через ESLint rule, tsconfig strict, pre-commit hook — это надёжнее текстовой инструкции |
| **Грабли, а не карта** | Официальная позиция Anthropic для поколения Claude 5: в CLAUDE.md — краткое описание репозитория и **неочевидные подвохи** («типы лежат в одном монолитном файле»), а не то, что модель прочитает из файловой системы сама. Роль памяти ушла в авто-память, детали — в скиллы по ссылке → [context-engineering-claude5.md](context-engineering-claude5.md) |

### Anti-patterns

| Anti-pattern | Почему плохо |
|---|---|
| **Auto-generated файлы без ревизии** | /init генерирует дубликат существующей документации: -3% resolve rate, +20% стоимость (ETH Zurich) |
| **Раздувание файла** | LLM удерживают ~150–200 инструкций; при росте деградация равномерная — модель начинает игнорировать ВСЕ правила |
| **Негативные инструкции** | «Не используй X» парадоксально увеличивает вероятность использования X. Лучше: «используй Y вместо X» |
| **Дублирование README/CONTRIBUTING** | Агенты и так читают эти файлы. Сошлись, не копируй |
| **Устаревшие команды** | Сменил npm на pnpm, но не обновил dotfile → агент ломает сборку. Периодически удаляй файл целиком и смотри что реально сломается |
| **Чувствительное в always-loaded** | MEMORY.md нельзя грузить в shared contexts (утечка данных) |
| **Чужие awesome-packs** | Нет нюансов проекта, зато есть рудименты, которые модели и так знают |

### Размеры файлов (подтверждённые лимиты)

| Инструмент | Рекомендация | Hard limit |
|---|---|---|
| CLAUDE.md | <150 строк | Нет (200K token context) |
| AGENTS.md (Codex) | — | **32 KiB** combined |
| GEMINI.md | <10K слов | Настраивается |
| Cursor Rules (.mdc) | <500 строк на файл | Нет |
| Windsurf Rules | — | **12 000 символов** на файл |

### Monorepo: паттерн организации

```
repo/
├── AGENTS.md              # Общие правила
├── packages/
│   ├── frontend/
│   │   └── AGENTS.md      # React-конвенции
│   └── backend/
│       └── AGENTS.md      # API-паттерны
├── agent_docs/            # Детальные документы (по ссылке)
└── CLAUDE.local.md        # Персональные настройки (в .gitignore)
```

---

## Архитектура памяти через файлы

### Спектр уровней памяти

| Уровень | Тип | Пример | Инфраструктура |
|---|---|---|---|
| **0 — Статические инструкции** | Написаны человеком, загружаются дословно | CLAUDE.md, AGENTS.md | Ноль |
| **1 — Авто-память** | Пишет агент, загружается при старте | Claude MEMORY.md, Windsurf Memories | Ноль (локальные файлы) |
| **2 — Файлы + семантический поиск** | Markdown + векторный индекс | OpenClaw memsearch (BM25 + vector) | Локальный embeddings |
| **3 — Внешние memory API** | Память вне контекстного окна | Mem0, [Supermemory](agent-memory.md#примечательные-системы) | Облачный сервис (у Supermemory есть и локальная версия) |
| **4 — Темпоральные графы** | Entity-relationship с временными метками | Graphiti/Zep | Neo4j/FalkorDB + MCP |

Файлы — «нулевой уровень» памяти (аудируемость, git-diff, ручная правка). Индексация и графы — надстройки, но source of truth остаётся в редактируемых файлах.

### Сравнение: Claude Code vs OpenClaw

| Параметр | Claude Code | OpenClaw |
|---|---|---|
| **Где хранится** | `~/.claude/projects/<id>/memory/` | Workspace: `memory/` |
| **Структура** | MEMORY.md (индекс) + topic-файлы | Дневные логи `YYYY-MM-DD.md` + MEMORY.md (curated) |
| **Автозагрузка** | Первые 200 строк MEMORY.md | Сегодня + вчера |
| **Поиск** | Нет нативного | Гибридный BM25 + vector |
| **Безопасность** | CLAUDE.local.md в .gitignore | MEMORY.md не грузится в shared contexts |

### Память в других инструментах

- **Gemini CLI:** `/memory add` дописывает в глобальный `~/.gemini/GEMINI.md`
- **Windsurf:** Cascade Memories — автогенерация, привязка к workspace
- **Cline:** Memory Bank — директория `memory-bank/` с файлами projectBrief, activeContext, systemPatterns
- **Cursor:** Memories (авто из чатов) + Notepads (beta) + паттерн Memory Bank от сообщества

---

## Наблюдаемые тренды

**Гибридная конвергенция:** AGENTS.md становится универсальным базовым слоем (аналог `.editorconfig`), а tool-specific директории (`.claude/rules`, `.cursor/rules`, `.windsurf/rules`) сохраняются для продвинутых функций.

## Открытые проблемы

| Проблема | Суть |
|---|---|
| **Конфликты правил** | CLAUDE.md запрещает X, AGENTS.md рекомендует — нет протокола приоритетов. Copilot признаёт: выбор **недетерминирован** |
| **Версионирование памяти** | MEMORY.md в git = шум в коммитах; вне git = потеря командного контекста |
| **Безопасность** | Prompt injection через конфиги: 40–84% success rate (Liu et al., 2025). CVE-2025-59944 — RCE в Cursor. Memory poisoning через PR |

---

## Экосистема и каталоги

| Ресурс | Что делает |
|---|---|
| [cursor.directory](https://cursor.directory) | Каталог Cursor-правил с голосованием |
| [awesome-cursorrules](https://github.com/PatrickJS/awesome-cursorrules) | Курированные примеры .cursorrules |
| [souls.directory](https://souls.directory) | Каталог SOUL.md-шаблонов (~81+ персон) |
| [SkillsMP](https://skillsmp.com) | Маркетплейс agent skills (SKILL.md) |
| [10xRules.ai](https://10xrules.ai) | Генерация AI coding rules из 100+ фреймворков |
| [block/ai-rules](https://github.com/nicepkg/ai-rules) | SSOT-менеджер для 11 агентов |
| [dotagent](https://github.com/paulrobello/dotagent) | Парсер/конвертер 12+ форматов |

---

## Источники

- [AGENTS.md — спецификация](https://agents.md/) — официальная документация стандарта
- [Claude Code — Memory & imports](https://code.claude.com/docs/en/memory) — `@`-импорты, иерархия CLAUDE.md (актуальная механика)
- [Claude Code — Hooks](https://code.claude.com/docs/en/hooks) — SessionStart/UserPromptSubmit, additionalContext
- [Codex — AGENTS.md](https://developers.openai.com/codex/guides/agents-md) — загрузка, merge root→cwd, override, лимиты (актуальная механика)
- [codex#17401](https://github.com/openai/codex/issues/17401) — запрос `@include` для AGENTS.md (статус: не реализован)
- [AAIF (Linux Foundation)](https://aaif.io/) — Agentic AI Foundation
- [souls.directory (GitHub)](https://github.com/thedaviddias/souls-directory) — каталог SOUL.md-шаблонов
- [ETH Zurich "Do Context Files Help?" (2025)](https://arxiv.org/abs/2602.11988) — эффективность context files на SWE-bench
- [Рефат @nobilix — разбор исследования](https://t.me/nobilix/229) — реактивный подход, практические рекомендации
- [Liu et al. "Your AI, My Shell" (2025)](https://arxiv.org/abs/2505.06554) — безопасность AI конфигов

## Связанные файлы

- [!context.md](!context.md) — сводка по Context Engineering, RAG, Memory
- [agent-memory.md](agent-memory.md) — 5 архитектур памяти AI-агентов (спектр уровней 0-4 из этого файла дополняет карту)
- [search-mechanics.md](search-mechanics.md) — как Claude Code, Cursor, Claude Projects ищут файлы
- [markdown-for-llm.md](markdown-for-llm.md) — оптимизация Markdown для LLM и RAG
- [../tools/openclaw.md](../tools/openclaw.md) — OpenClaw: пример архитектуры с Soul/Identity/Memory
- [../coding/claude-code.md](../coding/claude-code.md) — Claude Code: фичи, CLAUDE.md, субагенты
- [../plugins/!plugins.md](../plugins/!plugins.md) — экосистема плагинов (пересечение с маркетплейсами)
- [folder-navigation-files.md](folder-navigation-files.md) — навигационный файл в папке (README.md / index.md): имена, OKF, замеры
- [agent-memory-dreaming.md](agent-memory-dreaming.md) — слои памяти агента и dreaming (Anthropic, 2026): где в модели место MEMORY.md и загружаемого контекста
