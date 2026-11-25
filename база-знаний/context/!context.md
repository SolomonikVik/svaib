---
title: "Context Engineering, RAG, Memory — сводка знаний"
status: processed
added: 2026-01-30
updated: 2026-11-12
review_by: 2026-12-22
tags: [context-engineering, rag, memory, temporal-graphs, extraction, ai-dotfiles, index, progressive-disclosure, google-drive, integrations, icm, hybrid-search, agentic-rag, agentic-search, graphrag, lightrag, chunking, metadata, metrics, claude-5]
publish: false
---

# Context — Context Engineering, RAG, Memory

## Кратко

Дисциплина управления информацией, которую получает AI. Context Engineering — эволюция промптинга: не просто "как спросить", а "какой набор информации даст нужный результат". Включает: RAG (Retrieval-Augmented Generation — подтягивание релевантных документов), управление памятью, работу с контекстным окном, стратегии против "context rot" (деградация качества при перегрузке контекста). Ключевой принцип: контекстное окно — ограниченный ресурс, каждый токен должен быть полезен.

Знания о context engineering, RAG и memory — рабочий материал для продукта SVAIB (см. product/01_overview.md).

**Профайл:** Методологическая карта — концепции, архитектуры, принципы. Сюда: теория и классификации (что такое RAG, какие бывают архитектуры памяти, что такое context rot). Как это реализовано в конкретных продуктах (Claude Code, Cursor, Projects, ChatGPT) → [search-mechanics.md](search-mechanics.md).

## Ключевые направления

### Смена правил при смене поколения моделей

Набор инструкций — не вечный актив: то, что повышало качество на прежних моделях, на поколении Claude 5 его снижает. Anthropic сняла более 80% системного промпта Claude Code без измеримой потери на евалах. Шесть сдвигов: правила → суждение модели; примеры → выразительные интерфейсы инструментов; всё upfront → progressive disclosure через скиллы и отложенную загрузку инструментов; повторы → одно простое описание инструмента; память в CLAUDE.md → авто-память; markdown-спека → богатые референсы (HTML-мокап, код, тест-сьюты, рубрики). Роли слоёв расходятся: системный промпт — про продукт, CLAUDE.md — про грабли репозитория, скиллы — проводники к информации, референсы — глубина задачи. Практический вывод: при смене поколения инструкции **сокращают**, а не дополняют, и это отдельная работа (в Claude Code для неё есть `/doctor`). → [context-engineering-claude5.md](context-engineering-claude5.md); сторона формулировок и поведения модели → [../prompting/claude-5-prompting.md](../prompting/claude-5-prompting.md).

### Архитектуры памяти AI-агентов — широкая карта

Память агента можно организовать по-разному. Пять основных архитектур хранения: Knowledge Graph (явные связи между сущностями), Hierarchical (слои от деталей к обобщениям), Temporal Graph (факты с временными метками), Hypergraph (связи на 3+ узлов — групповые взаимодействия), Hybrid (комбинация). Жизненный цикл: extraction → storage → retrieval → evolution. Подробная карта архитектур, стратегий поиска, эволюции памяти и бенчмарков → [agent-memory.md](agent-memory.md).

### RAG (Retrieval-Augmented Generation)
Паттерн подачи AI релевантной информации из внешнего хранилища: чанкинг → эмбеддинги → vector store → retrieval → LLM. Главный сдвиг 2026 года — не «RAG против длинного контекста», а смена того, кто решает искать: агентные системы (Claude Code, Cursor, Windsurf, Amp) отказались от предварительного векторного индекса и отдают retrieval набором инструментов, а корпоративная сторона называет тот же переход context architecture. Предварительный индекс остаётся нужен там, где корпус недоступен агенту напрямую, где критична латентность и где права обязаны применяться фильтром до поиска. Внутри пайплайна отраслевой минимум прежний: гибридный поиск (BM25 + вектор + RRF + реранкер). Три направления эволюции: Agentic RAG (агент решает что искать), GraphRAG (поиск по графу связей), подход Karpathy (wiki-статьи вместо чанков). Для SVAIB: наш паттерн — Agentic RAG поверх файлов, и сдвиг года подтверждает выбор. Выбор архитектуры, реализации (QMD, MemPalace, GraphRAG) и бенчмарки → [rag.md](rag.md).

**Инженерия стека.** Качество retrieval определяется препроцессингом, а не поиском: дефект чанкинга ниже по потоку не чинится. Центральная развилка — размечен текст или нет. У markdown с заголовками границы тем уже проведены автором: чанк = раздел, перекрытие не нужно и вредно (втягивает соседнюю тему в вектор), заголовочный путь в теле чанка заменяет contextual retrieval. Нарезка по длине (400–512 токенов) — способ восстановить границы там, где их нет: транскрипт, скан, поток. У многотемного чанка появилось имя и метрика — semantic entanglement и Entanglement Index: вектор усредняет темы, и Top-K точность падает втрое против нарезки по смыслу. Матрёшка и квантизация сделали размерность и стоимость хранения настраиваемыми; отдельная векторная база до ~10M векторов не окупается против pgvector. Метаданные собираются при ingest (из фронтматтера и структуры — даром), фильтруются четырьмя стратегиями, права — всегда жёстким prefilter. LLM-судья может стоять и реранкером, но это не бесплатный апгрейд: цена на три порядка выше специализированного реранкера, на выходе перестановка без калиброванных баллов, position bias не лечится настройкой. Выгоднее дистиллировать судью в cross-encoder офлайн. Подробно → [retrieval-stack.md](retrieval-stack.md); измерение качества → [../evals/retrieval-evaluation.md](../evals/retrieval-evaluation.md).

### Метрики и числа — отдельный класс контекста

LLM-ассистент с бизнес-метриками работает не с текстом, а с числами и таблицами — у этого класса свои контекстные правила. Что попадает в промпт (срез, а не вся таблица; пороги ~50 строк / ~2k токенов), что считается в коде через tool-use (SQL, Python), почему vector RAG плохо подходит для расчётов. Ключевые архитектурные слои: snapshot для воспроизводимости, semantic layer с курированной метадатой, verified queries как curated шаблоны, MCP как канал доступа к данным. Подробная сводка по архитектуре и индустриальным паттернам (Hex, Dust, Omni, Cortex, Genie) → [../metrics/!metrics.md](../metrics/!metrics.md).

### Extraction — извлечение сущностей из текста

Шаг extraction в жизненном цикле памяти: unstructured text → structured entities. Задача: взять документ (протокол, заметку, отчёт) и вытащить конкретные сущности (цели, решения, люди, задачи) в структурированном формате.

**[langextract](https://github.com/google/langextract)** (Google, Apache 2.0) — Python-библиотека для LLM-based extraction. Chunking + параллельная обработка + multi-pass для длинных документов. Source grounding — каждый извлечённый факт привязан к позиции в тексте. Адаптация под домен через few-shot примеры, без fine-tuning. Поддержка: Gemini (основной), OpenAI, Ollama. Устанавливается через pip, можно интегрировать в скилл или субагент. Для SVAIB: кандидат на extraction-слой при массовой обработке документов клиента по онтологии.

### Temporal Knowledge Graphs — память с пониманием времени
Одна из пяти архитектур хранения памяти агентов (→ [agent-memory.md](agent-memory.md)). Решает ключевое ограничение обычного RAG — отсутствие темпоральности. Каждый факт/отношение имеет временные метки, конфликты разрешаются через invalidation. Bi-temporal model различает "когда произошло" и "когда узнали". Критично для продукта SVAIB: решения на встречах обновляются, AI должен знать что актуально сейчас. Два живых фреймворка: Graphiti (Zep, Neo4j, MCP-сервер) и Hindsight (Vectorize.io, PostgreSQL, биомиметическая память). Подробнее → [temporal-graphs.md](temporal-graphs.md). Практический опыт работы с Graphiti (метрики, кейсы, оптимизация) → [temporal-graphs-doronin.md](temporal-graphs-doronin.md)

### AI System Files — конфигурационные файлы для AI-ассистентов

Контракт контекста зависит также от рантайма: compaction меняет модельную историю, усечение выдачи инструмента не равно потере исходного файла, а восстановление сессии должно вернуть инструкции и адреса канонических источников. Проверки после повторного сжатия и resume — [контракт агентного рантайма](../coding/agent-runtime-contract.md); подача инструкций хуком — [перенос событий между хостами](../plugins/cross-harness-hooks.md).

Каждый AI coding-ассистент использует конфигурационные файлы двух типов: **инструкции** (CLAUDE.md, AGENTS.md, GEMINI.md — "как работать с проектом") и **персона/память** (soul.md, identity.md, memory.md — "кто ты и что помнишь"). Все сходятся на Markdown и иерархической загрузке по директориям. AGENTS.md движется к кросс-платформенному стандарту через AAIF (Linux Foundation, основатели: Anthropic, OpenAI, Block). Подробная карта 13 инструментов, кросс-чтение файлов, импорты и автозагрузка (`@import` у Claude vs его отсутствие у Codex), best practices, anti-patterns и лимиты → [ai-system-files.md](ai-system-files.md).

### File-based Memory (MD-файлы как память)

Файлы — «нулевой уровень» памяти агента (аудируемость, git-diff, ручная правка). Спектр уровней: 0 — статические инструкции (CLAUDE.md) → 1 — авто-память (MEMORY.md) → 2 — файлы + семантический поиск (OpenClaw memsearch) → 3 — внешние API (Mem0) → 4 — темпоральные графы (Graphiti/Zep). Индексация и графы — надстройки, но source of truth остаётся в редактируемых файлах. Подробнее о спектре → [ai-system-files.md](ai-system-files.md). Живая реализация уровней 0-1 на Obsidian + Claude Code (markdown-vault + agentic grep, PARA, KM-скиллы) — claudesidian → [../tools/ai-workspaces.md](../tools/ai-workspaces.md).

Память в файлах — не одна папка, а слои (Anthropic, 2026): транскрипты как первоисточник → заметки по ходу работы → вики со ссылками → маленький слой, загружаемый в каждую сессию. Слои обслуживает **dreaming** — фоновый проход между сессиями, который сверяет заметки с транскриптами, чинит ошибки, сливает дубли, строит вики и решает, что поднять наверх. Эксперименты: сильным моделям вредят правила «что записывать», вики и поиск сильнее вместе, общая страница для нескольких писателей теряет факты, одна ошибочная заметка уводит агента в сторону. → [agent-memory-dreaming.md](agent-memory-dreaming.md)

Паттерн персоны из OpenClaw: soul.md (ядро личности), identity.md (внешняя подача), user.md (контекст пользователя), memory.md (накопленные факты). Разделение «кто агент» от «что агент делает» — архитектурный паттерн, позволяющий ревьюить изменения в «душе» отдельно от «памяти». → [../tools/openclaw.md](../tools/openclaw.md)

### LLM Wiki — вики, поддерживаемая LLM

Паттерн (Karpathy, 2026): вместо RAG по сырым источникам — LLM инкрементально компилирует markdown-вики. Три операции: **Ingest** (обработать источник → обновить 10-15 страниц), **Query** (ответ на вопрос становится страницей вики — знание компаундится), **Lint** (периодический аудит целостности: противоречия, устаревшие факты, осиротевшие страницы). Ключевой инсайт: LLM отлично справляется с бухгалтерией знаний (кросс-ссылки, консистентность), от которой человек отказывается из-за экспоненциального роста maintenance burden. Паттерн работает на уровнях 0-1 спектра (markdown + git, без БД). Вызвал волну реализаций: llm-wiki-kit (MCP), sage-wiki, memex, atomic-knowledge, Basic Memory (OSS + облако, MCP, индекс full-text/семантика/граф). Подробнее → [llm-wiki.md](llm-wiki.md). Lint — ручной родственник dreaming, где фоновое обслуживание вики измерено → [agent-memory-dreaming.md](agent-memory-dreaming.md)

### Context Graphs — институциональная память решений

Концепция Foundation Capital (Ashu Garg, январь 2026): context graph = живая карта того, КАК организация принимает решения. "Decision traces" — записи reasoning за решениями (какие исключения, какой прецедент, кто одобрил). Модели commoditize, а decision traces — компаундящий proprietary актив. Агенты создают traces автоматически: траектория агента по системам = decision trace. Со временем из траекторий возникает мировая модель организации. Открытые вопросы: темпоральность (→ решается через [temporal-graphs.md](temporal-graphs.md)), governance, где хранить граф. Для SVAIB: наш product/ontology — по сути context graph для CEO. Подробнее → [context-graphs.md](context-graphs.md).

### Права доступа как часть контекстной архитектуры

Отдельный слой, который в file-first системах обычно вспоминают последним: что из найденного пользователю вообще можно показать. Три модели доставки контента — предындексация (быстро и качественно, но создаёт вторую копию данных и вторую, отстающую копию прав), live-запрос в источник (права всегда актуальны, возможностей меньше), выдача по метаданным ссылки под конкретного пользователя. Ключевое правило: **индекс отвечает за скорость, не за безопасность** — права проверяются в момент запроса; документированный контрпример — Nextcloud Context Chat, отвечающий по индексу в обход File Access Control. Для агента чтение уже равно выносу смысла, поэтому права на чтение и на действия разводятся отдельно. Проверять зрелость надо на изменениях entitlements (новый сотрудник, отзыв временного доступа, ушедший подрядчик), а не на demo. Механика → [permission-aware-retrieval.md](permission-aware-retrieval.md); агент как субъект прав → [../agents/agent-authorization.md](../agents/agent-authorization.md); что предлагают готовые платформы → [../tools/team-content-platforms.md](../tools/team-content-platforms.md).

### Архитектура markdown-native систем знаний — сборка всех слоёв

Синтез поверх остальных тем папки: как из открытых markdown-файлов собрать систему, с которой работают и люди, и агенты. Класс систем не имеет единого имени — file-over-app (файлы переживают приложения), local-first (владение и место исполнения), markdown-first knowledge base (формат и нативное чтение агентом), LLM wiki (операционный цикл), OKF (vendor-neutral упаковка знаний организации от Google Cloud); ICM — **не** название класса, это методология оркестрации этапов работы агента через папки. Главный тезис: такие системы ломаются не на качестве модели, а на слипании плоскостей, когда файловое дерево назначают одновременно хранилищем, поисковым индексом и моделью прав. Развести на четыре: содержимое (хранение, версии, экспорт) · контекст (поиск, связи, подача в окно) · права (кто и что вправе, включая агента) · действия (запись, публикация, guardrails, трасса). → [md-data-systems.md](md-data-systems.md)

### Реализация в приложениях

Теория выше описывает механизмы (RAG, temporal graphs, file-based memory). Как это реализовано в конкретных AI-инструментах (Claude Code, Cursor, Claude Projects, ChatGPT Projects) — механики поиска, уровни доступа, практические выводы для организации файлов → [search-mechanics.md](search-mechanics.md).

### Интеграция Google Drive + Claude Projects + Cowork

Тестирование (март 2026) выявило ключевой зазор в экосистеме Anthropic: что Cowork умеет писать (.docx, .md) — Claude в Projects не видит автоматически. Что Claude видит автоматически (нативные Google Docs) — Cowork не умеет писать. Целевая архитектура для клиентов SVAIB: клиент пишет в Google Docs → скрипт синхронизации → GitHub-репо (markdown) → Claude Project видит через RAG. Ещё один вариант моста — прямой доступ через Google Drive MCP (официальный сервер read+create; OSS `piotr-agier` — полноценная запись, Shared Drives, подключение к Cowork как custom connector), дополняющий, а не заменяющий GitHub-мост. Матрица совместимости форматов, варианты мостов → [claude_integrations_gdrive.md](claude_integrations_gdrive.md).

### Оптимизация Markdown-файлов для LLM и RAG

Консолидированное исследование (3 модели, февраль 2026) выявило ключевые принципы написания файлов, которые одинаково хорошо работают для человека, LLM и RAG-систем. Семь главных находок (все — консенсус или подтверждены бенчмарками): `description` в YAML — самое ценное одиночное улучшение для discovery; "summary first" из-за Lost in the Middle (-20%+ точности в середине контекста); каждая H2-секция — автономный чанк с повторением субъекта (-35% ошибок поиска, Anthropic Contextual Retrieval); структурный чанкинг по заголовкам превосходит семантический (70.5% vs 63.8%); YAML обрабатывается LLM как текст, не как структурированные данные; <300 строк, таблицы <20 строк, вложенность ≤2. Подход формализован в vendor-neutral стандарте OKF (Google Cloud, 2026). Подробнее → [markdown-for-llm.md](markdown-for-llm.md).

### Механики поиска AI-инструментов

Консолидированное исследование (3 модели, февраль 2026) по тому, как три основных инструмента технически находят файлы. Claude Code — агентный grep без индекса (Boris Cherny: "outperformed everything else by a lot"). Cursor — облачный semantic index (tree-sitter → Turbopuffer). Claude Projects — full context (<200K) или автоматический RAG (>200K, предположительно Contextual Retrieval). Главный вывод: имя файла — единственная оптимизация, работающая везде; Claude Code "ходит" по ссылкам, Cursor "сканирует" по смыслу. Оптимизировать файлы нужно под grep И embedding одновременно. Подробнее → [search-mechanics.md](search-mechanics.md).

### ICM — оркестрация через файловую структуру

ICM (Van Clief, McDermott, 2026) — методология, где файловая система заменяет code-level оркестрацию агентов. Порядок папок = последовательность этапов, содержимое папки = контекст этапа. Пять принципов (one stage one job, plain text interface, layered context loading, every output is an edit surface, configure the factory not the product) и пятислойная иерархия контекста (Layer 0-4: identity → routing → stage contract → reference → working). Ключевые инсайты: разделение reference (стабильные правила, internalize) vs working (per-run данные, transform) — разное когнитивное задание для модели; stage contracts как декларативный критерий достаточности контекста; токен-бюджеты ~5k vs ~42k показывают что staged loading в разы эффективнее монолитного. Работает для sequential workflows с human review; не работает для динамической навигации по произвольным задачам. Подробнее → [icm.md](icm.md)

### Navigation & Progressive Disclosure — как агент навигирует знания

Паттерны послойной навигации по файлам знаний: агент начинает с дешёвых операций (file tree, YAML descriptions) и углубляется только по необходимости (MOC hierarchy → wiki-link traversal → full content). Результат: минимум контекста при максимуме пользы. Навигация отвязана от файловой структуры — файлы находятся по связям, а не по путям. Формализовано как "skill graph" (Heinrich/@arscontexta, 2026) — по сути context engineering, хотя название отсылает к skills. Архитектура, элементы, верифицированная реализация → [skill-graphs/](skill-graphs/).

**Навигационный файл в папке.** Самый частый вход в послойную навигацию — файл в каждой папке со списком её содержимого. Единого имени нет: `index.md` (LLM Wiki, Google OKF — ближайшее к стандарту), `README.md` (репозитории, его показывает GitHub); `AGENTS.md` и `CLAUDE.md` в папке — скорее правила, чем карта. Агентные среды сами не подгружают ни README, ни index. Замеры: сильный агент обходит большой индекс и идёт к файлу напрямую, описание в шапке плюс поиск дешевле общего индекса. Практика сдвигается от индекса, который ведут руками, к собранному кодом из шапок → [folder-navigation-files.md](folder-navigation-files.md)

### Context Window Management
Управление ограниченным контекстным окном: что включить, что опустить, когда сжимать. Стратегии: progressive summarization, context rotation, priority-based selection.

### Context Rot
Деградация качества ответов при перегрузке контекста нерелевантной информацией. Больше контекста ≠ лучше. Нужна фильтрация и приоритизация.

## Связанные файлы

- [context-engineering-claude5.md](context-engineering-claude5.md) — новые правила сборки контекста для поколения Claude 5: шесть сдвигов, роли слоёв, ревизия накопленных инструкций
- [agent-memory.md](agent-memory.md) — обзорная карта архитектур памяти AI-агентов (5 типов storage, 9 стратегий retrieval, бенчмарки)
- [agent-memory-dreaming.md](agent-memory-dreaming.md) — слои памяти агента и dreaming — фоновая консолидация по транскриптам (Anthropic, 2026)
- [temporal-graphs.md](temporal-graphs.md) — Temporal Knowledge Graphs: Graphiti, Hindsight, bi-temporal model
- [temporal-graphs-doronin.md](temporal-graphs-doronin.md) — Graphiti на практике (опыт @kdoronin_blog)
- [../agents/!agents.md](../agents/!agents.md) — агентные системы (Memory как компонент)
- [context-graphs.md](context-graphs.md) — Context Graphs: decision traces, траектории агентов (Foundation Capital)
- [../tools/openclaw.md](../tools/openclaw.md) — пример архитектуры с Memory-компонентом (слабая темпоральность)
- [markdown-for-llm.md](markdown-for-llm.md) — анатомия Markdown-файла для человека + LLM + RAG (YAML, структура, чанкинг, связи)
- [retrieval-stack.md](retrieval-stack.md) — инженерный слой RAG: чанкинг, эмбеддинги, векторные базы, метаданные, реранкинг
- [search-mechanics.md](search-mechanics.md) — как Claude Code, Cursor, Claude Projects и ChatGPT ищут файлы (механики поиска, уровни доступа)
- [ai-system-files.md](ai-system-files.md) — карта конфигурационных файлов для AI-ассистентов: 13 инструментов, AGENTS.md стандарт, паттерн персоны, best practices
- [skill-graphs/skill-graphs.md](skill-graphs/skill-graphs.md) — Skill Graphs: навигация по знаниям, progressive disclosure, wikilinks (arscontexta)
- [skill-graphs/architecture.md](skill-graphs/architecture.md) — архитектура: Three-Space, 6Rs pipeline, hooks, верифицированный progressive disclosure
- [icm.md](icm.md) — ICM (Van Clief, 2026): оркестрация агентов через файловую структуру, 5 слоёв контекста, stage contracts, reference vs working
- [llm-wiki.md](llm-wiki.md) — LLM Wiki (Karpathy): паттерн инкрементальной вики — Ingest/Query/Lint, комьюнити-реализации, связь с arscontexta и ICM
- [folder-navigation-files.md](folder-navigation-files.md) — навигационный файл в папке для агента: имена, OKF, что подгружают среды, замеры
- [claude_integrations_gdrive.md](claude_integrations_gdrive.md) — Google Drive + Claude Projects + Cowork: матрица совместимости, зазоры чтения/записи, мосты, целевая архитектура для клиентов
- [permission-aware-retrieval.md](permission-aware-retrieval.md) — как права доступа доезжают до выдачи AI: три модели доставки контента, задержка ACL→индекс, чтение ≠ действие, edge cases
- [md-data-systems.md](md-data-systems.md) — архитектурный синтез: четыре плоскости markdown-native системы знаний, терминология класса, развилки проектирования
- [../metrics/!metrics.md](../metrics/!metrics.md) — архитектура метрик в LLM-ассистенте: semantic layer, snapshots, verified queries, MCP-каналы, форматы табличных данных в промпте
