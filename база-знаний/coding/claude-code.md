---
title: "Claude Code — AI-ассистент для разработки (CLI)"
source: "https://code.claude.com/docs"
source_type: docs
status: processed
added: 2026-01-30
updated: 2026-11-26
review_by: 2027-01-13
tags: [claude-code, tools, plugins, mcp, hooks, agents, anthropic, permissions, sandbox, remote-control, workflows, verification, routines]
publish: false
---

# Claude Code — AI-ассистент для разработки

## Кратко

Claude Code — CLI-инструмент Anthropic для AI-assisted разработки. Работает в терминале и IDE (VS Code, JetBrains). Расширяется через систему плагинов (Skills + Commands + Agents + Hooks + MCP + LSP). Ключевой инструмент проекта SVAIB — мы работаем внутри него каждый день. Public beta плагинов — с октября 2025. Текущая версия: v2.1.x (январь 2026).

## Система расширения Claude Code

Claude Code расширяется через 6 механизмов. Они могут использоваться отдельно или объединяться в плагины.

### Механизмы расширения

| Механизм | Что делает | Файлы | Расположение |
|----------|-----------|-------|-------------|
| **Skills** | AI-инструкции, активируемые по триггеру | `SKILL.md` в папках | `skills/` |
| **Commands** | Слэш-команды, вызываемые пользователем | `.md` файлы | `commands/` или `.claude/commands/` |
| **Agents** | Субагенты для изолированных подзадач | `.md` файлы | `agents/` или `.claude/agents/` |
| **Hooks** | Обработчики событий жизненного цикла | `hooks.json` + скрипты | `hooks/` |
| **MCP Servers** | Подключение к внешним сервисам (Model Context Protocol) | `.mcp.json` | корень проекта |
| **LSP Servers** | Code intelligence (Language Server Protocol) | `.lsp.json` | корень проекта |

**Связь:** Skills — подробнее в [knowledge/skills/!skills.md](../skills/!skills.md). Agents — в [knowledge/agents/!agents.md](../agents/!agents.md).

Отдельный вариант без локальной установки — [Skills over MCP](../agents/skills-over-mcp.md#совместимость-на-2026-11-26). Он зависит от режима запуска Claude Code и не сохраняет все возможности локального скилла.

### Без плагина (встроенные в проект)

Можно использовать все механизмы без создания плагина — просто положить файлы в `.claude/` проекта:
- `.claude/commands/` — слэш-команды
- `.claude/agents/` — субагенты
- `.claude/settings.json` — настройки проекта (включая ссылки на плагины)
- `CLAUDE.md` — системные инструкции для AI

Это то, как мы работаем в SVAIB сейчас: `/svaib-knowledge`, `/svaib-dev` и т.д. — это commands без плагина.

### Плагин (пакет для распространения)

Плагин = пакет, объединяющий несколько механизмов для распространения.

**Структура плагина:**
```
my-plugin/
├── .claude-plugin/
│   └── plugin.json           # ОБЯЗАТЕЛЬНО: манифест
├── skills/                    # Skills (папки с SKILL.md)
├── commands/                  # Слэш-команды
├── agents/                    # Субагенты
├── hooks/
│   └── hooks.json             # Конфигурация хуков
├── .mcp.json                  # MCP серверы
├── .lsp.json                  # LSP серверы
├── README.md
└── LICENSE
```

**Критическое правило:** Все компоненты ДОЛЖНЫ быть в корне плагина, НЕ внутри `.claude-plugin/`. Внутри `.claude-plugin/` — только `plugin.json`.

**Манифест (`plugin.json`):**
```json
{
  "name": "my-plugin",
  "version": "1.0.0",
  "description": "What this plugin does",
  "author": { "name": "...", "email": "..." },
  "keywords": ["tag1", "tag2"]
}
```

Обязательное поле — только `name`. Всё остальное опционально. Кастомные пути к компонентам через поля `commands`, `agents`, `skills`, `hooks`, `mcpServers`, `lspServers` — дополняют дефолтные директории, не заменяют.

**Переменные окружения:** `${CLAUDE_PLUGIN_ROOT}` — абсолютный путь к директории плагина (для скриптов, хуков, MCP).

## Установка и распространение плагинов

### Установка

```bash
# Через CLI
claude plugin install <plugin-name>@<marketplace>
claude plugin install <plugin> --scope project   # для проекта
claude plugin uninstall <plugin>
claude plugin update <plugin>

# Через UI
/plugin   # внутри Claude Code — менеджер плагинов
```

### Маркетплейсы

| Маркетплейс | Описание |
|------------|----------|
| **anthropics/claude-plugins-official** | Официальный, 53 плагина (январь 2026). Встроен по умолчанию |
| **anthropics/skills** | Skills-маркетплейс. Reference implementation стандарта Agent Skills (декабрь 2025). Скиллы для документов, creative, enterprise. Детали: [!skills.md](../skills/!skills.md) |
| **anthropics/life-sciences** | Плагины для life sciences |
| Сторонние | Любой Git-репо с `.claude-plugin/marketplace.json` |

Подключить сторонний: `/plugin marketplace add user-or-org/repo-name`

**Распространение** — Git-based, не NPM. Децентрализованные маркетплейсы (любой Git-репо). Поддержка веток/тегов (`owner/repo#branch`), пиннинг по SHA коммита.

### Scope установки

| Scope | Файл | Когда |
|-------|------|-------|
| `user` (default) | `~/.claude/settings.json` | Личные, для всех проектов |
| `project` | `.claude/settings.json` | Для команды, коммитится в git |
| `local` | `.claude/settings.local.json` | Для проекта, в .gitignore |
| `managed` | `managed-settings.json` | Только чтение |

**Для команды:** добавить плагины в `.claude/settings.json` → коммитнуть → коллеги доверяют папке → плагины устанавливаются автоматически.

## Hooks — обработчики событий

Hooks — автоматические перехватчики событий жизненного цикла Claude Code. 14 событий (PreToolUse, PostToolUse, UserPromptSubmit, Stop, SessionStart, SessionEnd, Notification, SubagentStart/Stop, PostToolUseFailure, PermissionRequest, TeammateIdle, TaskCompleted, PreCompact). Полный список событий, форматы ввода/вывода, matchers, конфигурация — в официальной документации.

**Документация:** [Hooks Guide](https://code.claude.com/docs/en/hooks-guide) (паттерны и примеры) | [Hooks Reference](https://code.claude.com/docs/en/hooks) (полная спецификация)

### Три типа хуков

| Тип | Что делает | Когда использовать |
|-----|-----------|-------------------|
| `command` | Bash/Python скрипт. stdin → проверка → stdout/exit code | Детерминированные правила: блокировать файлы, проверить формат, напомнить про скилл |
| `prompt` | LLM (Haiku по умолчанию) читает контекст, возвращает ok/not ok + reason | Проверки требующие понимания: "все задачи выполнены?", "это workaround или нормальное решение?" |
| `agent` | Субагент с доступом к файлам и инструментам, до 50 tool-use ходов | Верификация через действия: запустить тесты, проверить файлы, сравнить с ожидаемым |

**prompt и agent — ключевое обновление.** Раньше хук = "grep по словам". Теперь хук = "спроси AI, правильно ли я делаю". Prompt — одноходовая оценка (дёшево, 2-3 сек). Agent — полная проверка с инструментами (дороже, 10-60 сек).

### Экономика контекста (чего нет в документации)

Сами скрипты не засоряют контекст (живут на диске). Только stdout попадает в контекст AI, и только когда условие совпало. 20 хуков × каждое сообщение = 20 запусков скриптов, но если совпал 1 — в контекст попадает вывод только этого одного. Это экономнее CLAUDE.md, где ВСЕ правила грузятся ВСЕГДА.

**Риск накопления:** ~50-200 токенов за срабатывание. За 50 сообщений широкий grep = +5000-10000 токенов мусора. Подбирать ключевые слова точно.

### Контекст-инъекции в VSCode extension (эксперимент svaib, март 2026)

Экспериментально измерено, что именно инжектируется в контекст Claude Code при работе через VSCode extension и сколько стоит.

**Фиксированная стоимость сессии (~15% из 200k):**

| Что | Токены | Поведение |
|-----|--------|-----------|
| System prompt | ~5.9k | Статичен, один раз |
| System tools | ~7.6k | Статичны |
| Deferred tools (схемы незагруженных инструментов) | ~9.8k | Статичны |
| CLAUDE.md (корневой) | ~3.1k | Статичен, НЕ множится на каждый ход |
| MEMORY.md | ~9 токенов (индекс) | Статичен |
| Skills (описания триггеров) | ~2.8k (34 скилла) | Статичны |
| Agents (описания) | ~200 | Статичны |
| Autocompact buffer | ~33k | Зарезервировано системой |

**Динамическая стоимость за ход:**

| Инъекция | Токены за ход | Триггер | Повторяется |
|----------|---------------|---------|-------------|
| Чистая переписка (вопрос + ответ) | ~1.0-1.2k | Всегда | Да |
| **File modification reminder** | Пропорционально diff (~0.5-3k) | После Read/Edit файла Claude'ом | Да, на КАЖДЫЙ ход |
| **Подпапочный CLAUDE.md → @README** | ~1.5k за папку | Read любого файла в папке | Да, на КАЖДЫЙ Read |
| /context таблица | ~0.9k | Вызов /context | Каждый вызов |
| @ файл в чате | = размер файла | Пользователь прикрепил | Контролируемо |
| ide_selection (выделенный текст) | = размер выделения | Пользователь выделил | Контролируемо |
| ide_opened_file (уведомление) | ~20 | Пользователь открыл таб | Только уведомление |

**File modification reminders — главный скрытый пожиратель:**
- Триггер: Claude прочитал (Read) или отредактировал (Edit) файл. После этого file watcher VSCode extension на КАЖДЫЙ последующий ход инжектирует `<system-reminder>` с diff'ом этого файла
- Размер пропорционален области изменения (контекст вокруг каждого изменённого места), НЕ всему файлу
- Файлы изменённые пользователем вне Claude НЕ отслеживаются, если Claude их не читал в этой сессии
- Каскадно подгруженные файлы (через @README в подпапочных CLAUDE.md) тоже НЕ отслеживаются
- Накопление: 5 файлов × 1k diff = +5k токенов на КАЖДЫЙ ход = 2.5% контекста за ход
- Известные issues: [#4464](https://github.com/anthropics/claude-code/issues/4464), [#9388](https://github.com/anthropics/claude-code/issues/9388), [#21693](https://github.com/anthropics/claude-code/issues/21693), [#9614](https://github.com/anthropics/claude-code/issues/9614)

**Каскадная загрузка через подпапочные CLAUDE.md:**
- Если в папке есть CLAUDE.md с директивой `@README.md`, то при КАЖДОМ Read любого файла из этой папки платформа инжектирует полный README.md (~1-1.5k токенов)
- Не кэшируется, не дедуплицируется — каждый Read = повторная загрузка

**Что НЕ влияет на контекст:**
- Открытые табы в VSCode (только уведомление ide_opened_file ~20 токенов)
- Файлы modified в git, но не прочитанные Claude в текущей сессии
- Файлы изменённые пользователем вне Claude (если Claude их не читал)

**Контекст-гигиена перед длинной сессией:**
1. Минимизировать количество файлов, которые Claude читает/редактирует
2. Удалить подпапочные CLAUDE.md с `@README.md` (бесплатная экономия)
3. Для чистых ревью-сессий без правок — рассмотреть CLI вместо VSCode extension (нет file watcher)
4. Мониторить через `/context` — показывает текущее потребление по категориям

Источник: эксперимент svaib, 12 марта 2026. Серия из 25+ замеров с контролируемыми переменными.

### Подгрузка файлов в промпт: VS Code extension vs CLI

| Синтаксис | VS Code extension | CLI |
|-----------|-------------------|-----|
| `@file.md` в тексте промпта | Резолвит путь, инжектирует содержимое файла в контекст | Остаётся текстом, не подгружает |
| `` `!cat file.md` `` | Preprocessing: выполняет команду, вставляет результат | То же — preprocessing работает везде |

**Практика:** если работаешь в CLI и нужно подгрузить файл в промпт — используй `` `!cat path/to/file.md` ``. `@file` — только для VS Code extension.

Источник: эксперимент svaib, 18 марта 2026.

**Фильтрация stdout:** скрипт должен выводить минимум — диагноз + рекомендацию, НЕ сырой лог билда. Пример хорошего вывода: "ОШИБКА: бинарники старее исходников → пересобери". Пример плохого: весь output сборки.

### Когда хук, когда скилл

- **Хук** = гардрейл: агент повторяет нежелательное действие → блокируй или напоминай. Примеры: пишет workaround вместо нормального решения, забывает пересобрать, удаляет файлы
- **Скилл** = знание: агент не понимает контекст домена → объясни. Примеры: неправильные единицы в отчёте, не знает терминологию проекта, нужна методология
- **Правило:** если ошибка повторяется 3+ раза — это кандидат на хук. Если агент не знает как правильно — это кандидат на скилл
- **Перед заведением хука** — прогнать правило по накопленным транскриптам всухую: сколько раз оно сработало бы и сколько из них ложно. Класс правила, три критерия его завершённости и типовые ловушки проектирования проверок — [../skills/rule-enforcement.md](../skills/rule-enforcement.md)

### Практическое значение

**Для скиллов:** Хуки решают главную проблему автоматической активации. Без хуков AI "забывает" проверить скиллы (~20% успешности). Хук на UserPromptSubmit — надёжность ~84%. Подробнее: [skill-activation.md](../skills/skill-activation.md).

**Re-inject после компакции:** SessionStart с matcher `compact` — вставляет напоминания обратно в контекст после сжатия. Критично для длинных сессий.

**Защита от бесконечного цикла:** Stop-хук может пушить агента продолжать → агент останавливается → хук опять пушит. Решение: проверять поле `stop_hook_active` и пропускать если `true`.

### Stop hook — практика реализации (из опыта svaib)

**Stop хук НЕ получает текст ответа.** stdin содержит только метаданные: `{session_id, transcript_path, cwd, permission_mode, hook_event_name, stop_hook_active}`. Чтобы проверить что Claude написал — читай файл по `transcript_path`.

**Транскрипт = JSONL.** Каждая строка — JSON с полем `type`: `user`, `assistant`, `result`, `system`, `queue-operation`, `file-history-snapshot`, `progress`. Формат assistant-записи: `{"type": "assistant", "message": {"content": [{"type": "text", "text": "..."}, {"type": "tool_use", ...}]}}`. Один ход Claude = несколько JSONL-строк (text + tool_use + text).

**Ловушка: системные записи сдвигают текст от конца файла.** После assistant-сообщения и ДО запуска хука система дописывает `queue-operation` (~140 B) + `file-history-snapshot` (~1.4 KB). Если Claude вызывал инструменты — между текстом и концом файла 10-30 KB записей tool_use + result. Буфер чтения от конца должен быть достаточным (50 KB надёжно, <1 мс на SSD).

**Читать только последний ход.** При парсинге хвоста: встретил `type: "user"` → обнулить собранный текст. Тогда остаётся только текст после последнего сообщения пользователя. Без этого — ложные срабатывания на фразах из предыдущих ходов.

**Блокировка остановки:** stdout `{"decision": "block", "reason": "..."}`. Поле `reason` обязательно — попадает в контекст Claude. Тишина (exit 0, пустой stdout) = хук пропускает, Claude останавливается. Формат `decision: "block"` — для Stop и SubagentStop. Для PreToolUse другой формат: `hookSpecificOutput` с `permissionDecision`.

**Конфиг** — `.claude/settings.json` (проектный, коммитится). Пути через `$CLAUDE_PROJECT_DIR`. Timeout в секундах. Альтернатива JSON-блокировке: exit code 2 (но JSON с reason информативнее).

**Рабочий пример:** `.claude/hooks/check_deferred_actions.py` — ловит deferred-action фразы ("в следующий раз", "I'll remember for future"). Источник: собственная разработка, февраль 2026.

### Паттерны использования (community)

**1. Reminder через command-хук (UserPromptSubmit)** — напоминает про инструменты/процессы когда видит ключевые слова. Пример: grep по "depend|library|npm" → напомнить использовать Context7 MCP.

**2. Проверка качества через prompt-хук (Stop)** — LLM проверяет: "все задачи выполнены?", "нет ли workaround в коде?". Дешевле и умнее чем bash grep.

**3. Auto-continue (Stop)** — пушит Claude продолжать когда он останавливается. Важно: использовать `stop_hook_active` чтобы не зациклиться.

**4. No-fallback policy (PreToolUse)** — warning хук: если агент пишет workaround/fallback → напоминает про policy и предлагает правильный подход.

**Скилл для разработки хуков:** плагин `plugin-dev` от Anthropic содержит скилл `hook-development` — полное руководство с примерами всех событий, типов, matchers. Установка: `/plugin install plugin-dev@claude-plugins-official`. [GitHub](https://github.com/anthropics/claude-code/blob/main/plugins/plugin-dev/skills/hook-development/SKILL.md). При работе с хуками — использовать этот скилл вместо ручного похода в доки.

**Управление хуками:** `/hooks` меню внутри Claude Code — просмотр активных хуков, добавление через UI, одобрение изменений. Хуки подхватываются при старте сессии (snapshot), изменения settings.json на лету не применяются.

Источники: [тред @bcherny](https://x.com/bcherny/status/2021699851499798911), @elkornacio + community discussion, февраль 2026.

## Agents — субагенты

Субагенты — изолированные AI-агенты для подзадач. Создание/управление: `/agents`. Файл: `.claude/agents/name.md` (YAML frontmatter с name, description, tools, skills + system prompt в теле). Scope: project (`.claude/agents/`) или user (`~/.claude/agents/`).

**Skills в субагентах:** субагенты **НЕ наследуют skills от родителя**. Указывать явно: `skills: ["skill-name"]` в YAML. При dispatch загружается **весь SKILL.md целиком**, но progressive disclosure (bundled resources, файлы по ссылкам) **не работает** (источник: курс Anthropic, не проверено на практике). Рекомендация: для субагентных skills держать всю информацию в самом SKILL.md.

**Паттерн:** main agent делает основную работу, sub-agents (code review, testing) работают в изолированных контекстах, возвращают только результаты — context-efficient approach. Цель по [офдоке](https://code.claude.com/docs/en/sub-agents): сберечь контекст основной сессии — субагент берёт на себя побочную задачу, которая завалила бы разговор результатами поиска, логами и содержимым файлов, и возвращает только выжимку; типовое применение — исследование кодовой базы ([best practices](https://code.claude.com/docs/en/best-practices)).

**Страж отчётов:** Write в субагенте (и у teammate) отклоняет `.md`, чьё имя начинается с `REPORT`, `SUMMARY`, `FINDINGS` или `ANALYSIS` (регистр не важен): «Subagents should return findings as text, not write report files». Отключить нельзя, в документации не описано ([issue #44657](https://github.com/anthropics/claude-code/issues/44657)). Другое начало имени (`draft_summary.md`) проходит; Edit и Bash страж не проверяет.

## Dynamic Workflows

Claude пишет собственный харнес на лету под конкретную задачу. Механика: исполняется JavaScript-файл со специальными функциями создания и координации субагентов — каждый субагент получает своё контекстное окно и изолированную задачу.

Три проблемы, которые это решает: **agentic laziness** (агент останавливается раньше, чем задача решена), **self-preferential bias** (агент предпочитает собственный результат при проверке — «верификатор с личным интересом не бывает честным»), **goal drift** (постепенная потеря требований на длинной дистанции).

Шесть паттернов:

| Паттерн | Суть |
|---|---|
| **Classify-and-act** | Классификатор определяет тип задачи и маршрутизирует к нужным агентам |
| **Fan-out-and-synthesize** | Разбить на подзадачи, выполнить параллельно, синтезировать |
| **Adversarial verification** | Отдельные агенты проверяют работу по рубрике |
| **Generate-and-filter** | Сгенерировать много вариантов, отфильтровать по рубрике, дедуплицировать |
| **Tournament** | N агентов решают задачу разными подходами, судья определяет победителя попарным сравнением |
| **Loop until done** | Спаунить агентов до выполнения условия («нет новых находок»), а не фиксированное число проходов |

Применения из практики Anthropic: миграции кода (Bun переписан с Zig на Rust через workflows — один промпт, 11 дней, детали кейса → [../prompting/model-elicitation.md](../prompting/model-elicitation.md)), ранжирование больших наборов (1000+ элементов турниром), root cause analysis независимыми гипотезами, триаж очередей, проверка документов на соответствие CLAUDE.md специализированными верификаторами.

**Границы.** Workflows тратят заметно больше токенов и оправданы на сложных дорогих задачах — «параллелизм и специализация должны окупить стоимость координации». Для обычного кодинга и одношаговых запросов — избыточны. Практика: явно называть нужный паттерн в промпте, задавать бюджет токенов, сохранять удачные в `~/.claude/workflows` или в скиллы.

**Потолок параллельности (замер 28.08.2026).** Одновременных `agent()` в одном workflow — `min(16, число CPU − 2)`: на 4-ядерной машине это 2, остальные вызовы ждут в очереди и не теряются; документированного override нет. У обычного инструмента `Agent` свой потолок — `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` в `env` settings.json (по умолчанию 20), от CPU он не зависит. Практика: параллельных исполнителей запускать несколькими `Agent` одним сообщением, Workflow оставлять конвейерам «найти → проверить»; на малом числе ядер узкое место — не агенты, а локальные тесты с docker в параллельных worktree.

## Verification loops

Повторяющийся цикл, где агент проверяет свою работу (тесты, линтеры, кастомные проверки) и чинит упавшее до перехода дальше. Встроенная точка входа — скилл `/verify`; дальше — интеграция тулчейна, code review на PR, GitHub Actions, скиллы валидации спеки, рубрики в Claude Managed Agents (отдельный агент-грейдер, провалы автоматически уходят на переделку).

Четыре паттерна развёртывания собственных verification-скиллов:

- **Standalone** — вызывается намеренно для сквозных проверок (security, accessibility)
- **Embedded** — шаги проверки дописаны в тело порождающего скилла, срабатывают автоматически
- **Chained** — скилл по завершении вызывает следующий; резервировать для устоявшихся процессов (стоимость токенов)
- **PR-wide** — автоматически на каждый pull request, включать после того как цепочки стабилизировались

Рекомендация источника: начинать со встроенного `/verify`, документировать точные команды сборки и тестов в CLAUDE.md, проверять embedded-верификацию на свежих задачах.

## Loops и Routines

Повторяющаяся задача по расписанию (cron для Claude): **loop** исполняется локально, **routine** — в облаке (машину можно выключить). Отличие от dynamic workflow: workflow — одна задача, разбитая на стадии; loop/routine — одна и та же задача, запускаемая снова и снова (раз в 5 минут, час, день) без переноса контекста между запусками. Практика Anthropic: ~20–30 ежедневных routines сами обслуживают кодовые базы — чистка dead code, авто-ship раскатанных экспериментов, дописывание/удаление тестов, унификация дублирующихся абстракций (→ [../prompting/model-elicitation.md](../prompting/model-elicitation.md)).

## Ревизия конфигурации: `/doctor`

Команда помогает «rightsize» скиллы и файлы CLAUDE.md — подсказывает, что стало избыточным. Появилась вместе с поколением Claude 5, где накопленные под прежние модели инструкции ухудшают результат. Контекст сдвига → [context/context-engineering-claude5.md](../context/context-engineering-claude5.md).

## Отложенная загрузка инструментов

Инструменты подгружают полные определения не сразу, а когда понадобились: в контексте изначально висят только имена, схема запрашивается поиском по ним. Частный случай progressive disclosure, перенесённый с уровня документов на уровень tool definitions — снимает часть постоянной нагрузки на контекст при большом числе подключённых MCP-серверов.

## Headless-режим (`claude -p`)

`claude -p` — non-interactive CLI-вызов (не интерактивная сессия): скрипты, харнесы, автоматизация. Отличается поведением от интерактивного режима — три находки из эксплуатации eval-харнеса (найдено 17.07.2026, meeting-analysis eval-инстанс):

1. **Насыщенный параллелизм деградирует исполнение.** При множестве одновременных `claude -p`-подпроцессов часть (кластерно, обычно в конце волны запуска) возвращает `rc=0`, но модель фактически не читает промпт — пустой diff/no-op + короткий вывод или обрывок системного текста вместо реальной работы. Не баг конкретного скрипта-обёртки — общее свойство headless-режима под нагрузкой. Митигация: детектировать сигнатуру (пустой результат + аномально короткая длительность/вывод) и ретраить, держать внешний параллелизм запуска в разумных пределах (не десятки одновременных `claude -p`).
2. **Делегирование субагенту (`Agent`/`Task`) работает, включая параллельный fan-out (обновлено 28.08.2026, Эрик).** История: вывод 17.07 «структурно не работает, handoff classifier» не подтвердился; перепроверка 22.07 (Claude Code 2.1.217) подтвердила одиночное foreground-делегирование (реальный прогон: 1146-строчный транскрипт, opus, 594с, все файловые правки на месте) и зафиксировала «параллельный fan-out нескольких `Task` в non-TTY headless виснет» ([issue #56540](https://github.com/anthropics/claude-code/issues/56540)). **Это наблюдение устарело:** на текущем Claude Code и в Claude Agent SDK (programmatic `agents={...}`) параллельные субагенты работают — правило «один субагент за раз» снято, в том числе в `prompt.md` autonomous-runner. Действующие границы: (а) `Agent` умеет async/background-запуск, но **фоновый субагент может не пережить завершение головной `-p`-сессии** — только foreground с ожиданием результата; (б) прогон с делегированием заметно дольше инлайн-варианта — закладывать таймауты с запасом. Протокол перепроверки 22.07 — `01_company/02_team/erik-shakov/_private/dev/evals/meeting-analysis/runs/subagent-recheck-2026-07-22/`.
3. **Промпт может случайно самоактивировать существующий Skill.** Если текст промпта достаточно похож на описание/триггер установленного Skill, Claude Code инжектит `<skill-instructions>` поверх пользовательского промпта — модель уходит читать инструкции скилла вместо содержательной работы. Фикс: `--disable-slash-commands` в headless-вызове, если скиллы для задачи не нужны (напр. пайплайн читается напрямую через `Read`, а не через активацию Skill).

## Безопасность

### Лицензия и региональная доступность

Claude Code не является OSS-харнессом: [его лицензия](https://github.com/anthropics/claude-code/blob/main/LICENSE.md) сохраняет права Anthropic и отсылает к Commercial Terms. Публичный репозиторий и открытый sandbox runtime не меняют лицензию самого CLI.

Региональные правила Anthropic распространяются на Claude Code, включая использование через облачные платформы; смена модельного endpoint не даёт опубликованного исключения. Текущая политика и границы правового вывода — в [региональной доступности харнессов](harness-regional-availability.md). Программная обёртка CLI и лицензии её компонентов — в [Claude Agent SDK](../agents/claude-agent-sdk.md).

### Изоляция и разрешения

- **Файловая изоляция** — macOS Seatbelt, Linux namespaces. Claude Code может работать только с разрешёнными директориями
- **Сетевая изоляция** — только одобренные серверы
- **Permission tiers** — default, plan, acceptEdits, bypassPermissions
- **Плагины кешируются** — Claude Code копирует файлы плагина в кеш-директорию (не запускает in-place). Path traversal невозможен — `../` не работает после установки
- **Отдельного sandboxing для плагинов нет** — работают в рамках общей модели разрешений Claude Code
- **Sandbox runtime** — `/sandbox` включает open-source изолированную среду ([sandbox-runtime](https://github.com/anthropic-experimental/sandbox-runtime)). File + network isolation. Меньше запросов на разрешение внутри песочницы. Windows — скоро.

### Permissions — управление разрешениями

Команда `/permissions` — настройка allow/block списков. Wildcard синтаксис для точечного контроля:

| Паттерн | Что разрешает |
|---------|--------------|
| `Bash(npm run *)` | Все npm run команды |
| `Bash(uv run *)` | Все uv run команды |
| `Edit(/docs/**)` | Редактирование всего в /docs/ |
| `WebFetch(domain:*)` | Все домены |
| `WebFetch(domain:github.com)` | Конкретный домен |

Хранение:

| Файл | Scope | Git |
|------|-------|-----|
| `.claude/settings.json` | project (команда) | да |
| `.claude/settings.local.json` | local (только я) | нет (.gitignore) |
| `~/.claude/settings.json` | global (все проекты) | нет |

Рекомендация (Boris Cherny, Anthropic): коммитить permissions в `settings.json` чтобы вся команда работала с одинаковыми настройками.

Источник: [тред @bcherny, февраль 2026](https://x.com/bcherny/status/2021699851499798911)

## Кастомизация

### Spinner verbs (CLI only)

Кастомные глаголы в спиннере вместо стандартных "Thinking...", "Analyzing...". Показываются и в анимации, и в итоге ("Pondered for 1m 6s"). Настройка в settings.json:

```json
{
  "spinnerVerbs": {
    "mode": "append",    // добавить к стандартным
    "verbs": ["Pondering", "Crafting"]
  }
}
```

`mode`: `"append"` (добавить к дефолтным) или `"replace"` (заменить полностью).

**Только CLI.** В VS Code extension не работает — у расширения свой UI-индикатор. Проверено февраль 2026.

### Output styles

`/config` → output style. Меняет КАК Claude отвечает:

| Стиль | Поведение | Когда полезно |
|-------|----------|---------------|
| **default** | Молча делает работу, показывает diff | Обычная работа |
| **explanatory** | Объясняет архитектуру, паттерны, причины по ходу работы | Разбор чужого кода, изучение нового проекта |
| **learning** | Не делает за тебя, а коучит: объясняет что и почему менять | Обучение, менторинг |
| **кастомный** | Свой стиль вывода | Любые специфические требования к формату |

Рекомендация Бориса Черного: `explanatory` при знакомстве с новой кодовой базой.

Кастомные стили можно включать в плагины (папка `outputStyles/` в плагине).

### Effort level

`/model` → выбор effort level. Контролирует сколько токенов Claude тратит на размышления:

| Уровень | Поведение | Когда |
|---------|----------|-------|
| **Low** | Минимум токенов, быстрые ответы | Тривиальные задачи, высокий объём |
| **Medium** | Баланс | Обычная работа |
| **High** | Максимум токенов, глубокое рассуждение | Сложный анализ, рефакторинг, архитектура |

Effort и thinking budget — независимые параметры. High effort без thinking = больше токенов на ответ, но без reasoning. High effort + thinking = максимальное качество.

Рекомендация Бориса Черного: High для всего, не жалеть токены — разница в качестве заметна, особенно на рефакторинге.

**В VS Code extension:** отдельной настройки effort нет. Есть выбор модели и toggle "Thinking". Через CLI — `/model`.

### Общие настройки

**37 настроек, 84 env vars.** Поле `"env"` в settings.json позволяет задать переменные окружения без wrapper-скриптов:

```json
{
  "env": {
    "SOME_VAR": "value"
  }
}
```

Рекомендация: коммитить settings.json в git чтобы команда работала с одинаковой конфигурацией.

Источник: [тред @bcherny, февраль 2026](https://x.com/bcherny/status/2021699851499798911). [Доки по настройкам](https://code.claude.com/docs/en/settings).

## Известные баги (январь 2026)

1. **Inline `mcpServers` в plugin.json молча игнорируются** (GitHub #16143) — обходить через `.mcp.json` файл
2. **Strict schema validation** молча дропает плагины с неизвестными полями (GitHub #20409) — нет ошибки
3. **Конфликт зарезервированных имён** с официальным маркетплейсом (GitHub #18329)

## Agent Teams (experimental, февраль 2026)

Координация нескольких независимых сессий Claude Code как команды: leader + teammates, общий task list, прямая коммуникация между агентами. В отличие от субагентов — полностью отдельные сессии со своими контекстными окнами. Delegation mode (Shift+Tab) — лидер только координирует, не кодит. Plan approval — teammate планирует, лидер одобряет. Включение: `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS: "1"` в settings.json. Детали: [agent-teams.md](agent-teams.md). [Офиц. доки](https://code.claude.com/docs/en/agent-teams).

## Remote Control (февраль 2026)

Продолжение локальной сессии с любого устройства (телефон, браузер) через claude.ai/code. Сессия работает на твоей машине, удалённый клиент — окно в неё. Замена ngrok/sshd-костылям. Sandboxing выключен по умолчанию (`--sandbox` флаг). [Документация](https://code.claude.com/docs/en/remote-control).

## Примечательные плагины

### Playground — интерактивные HTML-интерфейсы

**Плагин:** `playground` из `anthropics/claude-plugins-official`
**Установка:** `/plugin install playground@claude-plugins-official`

Генерирует self-contained HTML-файлы с интерактивными контролами, live preview и кнопкой "Copy prompt". Вместо текстового вывода — визуальный интерфейс, который пользователь крутит руками, а потом копирует результат обратно в Claude.

**6 встроенных шаблонов:**

| Шаблон | Назначение |
|--------|-----------|
| **design-playground** | Визуальные решения: цвета, отступы, тени, типографика |
| **data-explorer** | Построение запросов: SQL, API, regex |
| **concept-map** | Карты знаний, scope mapping |
| **document-critique** | Ревью документов: approve/reject/comment на каждый пункт |
| **diff-review** | Code review: построчные комментарии |
| **code-map** | Визуализация архитектуры кодовой базы |

**Как работает:** Скилл активируется когда задача визуальная, структурная или когда input space большой и текстом выразить неудобно. Claude генерирует HTML → открывается в браузере → пользователь взаимодействует → копирует промпт → Claude применяет.

**Применение для SVAIB:** Playground можно включить в клиентский плагин как визуальный слой. Кастомные шаблоны (ревью протокола встречи, карта проекта, настройка формата отчётов) создают "вау-эффект" — клиент ожидает чат, а получает интерфейс. Подробнее о клиентском применении — в [tools/cowork.md](../tools/cowork.md), секция "Связь с продуктом SVAIB".

### Claude-mem — постоянная память между сессиями

**Плагин:** `claude-mem` от thedotmack
**Установка:** `/plugin marketplace add thedotmack/claude-mem` → `/plugin install claude-mem`
**GitHub:** https://github.com/thedotmack/claude-mem

Решает context rot: автоматически захватывает наблюдения через lifecycle hooks (SessionStart, UserPromptSubmit, PostToolUse, Stop, SessionEnd), сжимает через AI, инжектит релевантный контекст в будущие сессии. SQLite + Chroma vector DB. 3-слойный progressive disclosure: search (compact index, ~50-100 токенов) → timeline (хронологический контекст) → full details (~500-1000 токенов). ~10x экономия токенов по сравнению с полной загрузкой. Web viewer на localhost:37777. AGPL-3.0. Наш опыт: ~10-15% повышение качества и точности работы агентов.

---

## Связь с другими темами

- **plugins/** — Плагины как формат и экосистема: спецификация, маркетплейсы, best practices, enterprise-фичи. См. [!plugins.md](../plugins/!plugins.md)
- **skills/** — Skills как часть экосистемы Claude Code. Формат SKILL.md, паттерны проектирования. См. [!skills.md](../skills/!skills.md)
- **agents/** — Субагенты Claude Code. См. [!agents.md](../agents/!agents.md)
- **Superpowers** — крупнейший плагин, эталонный пример. См. [skills/superpowers.md](../skills/superpowers.md)
- **Cowork** — Anthropic перенёс ту же plugin-архитектуру в GUI для knowledge workers (sales, legal, finance). Формат плагинов идентичен. См. [tools/cowork.md](../tools/cowork.md)
- **Механика поиска Claude Code** — как Claude Code ищет файлы (агентный grep без индекса, двухмодельная архитектура, сравнение с Cursor и Claude Projects). См. [context/search-mechanics.md](../context/search-mechanics.md)
- **AI System Files** — CLAUDE.md в контексте ландшафта (AGENTS.md, GEMINI.md, soul.md), кросс-чтение, стандартизация AAIF, best practices и лимиты. См. [context/ai-system-files.md](../context/ai-system-files.md)
- **Context engineering под Claude 5** — почему накопленные инструкции и скиллы приходится сокращать при смене поколения моделей. См. [context/context-engineering-claude5.md](../context/context-engineering-claude5.md)
- **Сторонние модели и Agent SDK** — шлюз через `ANTHROPIC_BASE_URL`, позиция Anthropic, сравнение с Codex, ловушки Agent SDK на модели OpenAI. См. [third-party-models.md](third-party-models.md)
- **Claude Agent SDK** — программное управление тем же runtime и границы лицензий его компонентов. См. [claude-agent-sdk.md](../agents/claude-agent-sdk.md)
- **Региональная доступность** — лицензия CLI, условия сервисов и ограничения использования из РФ. См. [harness-regional-availability.md](harness-regional-availability.md)

## Источники

- [Plugins Reference — Claude Code Docs](https://code.claude.com/docs/en/plugins-reference)
- [Discover and Install Plugins](https://code.claude.com/docs/en/discover-plugins)
- [Claude Code Plugins Announcement (Oct 2025)](https://claude.com/blog/claude-code-plugins)
- [anthropics/claude-plugins-official (GitHub)](https://github.com/anthropics/claude-plugins-official)
- [Claude Code Sandboxing](https://www.anthropic.com/engineering/claude-code-sandboxing)
- [A harness for every task: dynamic workflows in Claude Code](https://claude.com/blog/a-harness-for-every-task-dynamic-workflows-in-claude-code)
- [Building verification loops in Claude Code with skills](https://claude.com/blog/building-verification-loops-in-claude-code-with-skills)
