# Context — Context Engineering, RAG, Memory

Управление информацией для AI: RAG, память, контекстное окно, AI system files (CLAUDE.md/AGENTS.md), стратегии против context rot.

**Границы:** Сюда — КАК обеспечить AI нужной информацией. НЕ сюда: КАК сформулировать запрос (-> prompting/), конкретная структура knowledge/ (-> knowledge/README.md).

## Файлы

- [!context.md](!context.md) — сводка знаний
- [context-engineering-claude5.md](context-engineering-claude5.md) — новые правила сборки контекста для поколения Claude 5: шесть сдвигов, роли слоёв (system prompt / CLAUDE.md / skills / references), ревизия накопленных инструкций
- [agent-memory.md](agent-memory.md) — обзорная карта: 5 архитектур хранения, 9 стратегий поиска, бенчмарки (survey arxiv 2602.05665)
- [agent-memory-dreaming.md](agent-memory-dreaming.md) — слои памяти агента и dreaming — фоновая консолидация по транскриптам (исследование Anthropic, 2026): эксперименты, принципы, связь со svaib
- [temporal-graphs.md](temporal-graphs.md) — deep dive: Graphiti, Hindsight, bi-temporal model
- [temporal-graphs-doronin.md](temporal-graphs-doronin.md) — Graphiti на практике: метрики, кейсы, оптимизация (опыт @kdoronin_blog)

- [context-graphs.md](context-graphs.md) — Context Graphs: decision traces, траектории агентов, институциональная память (Foundation Capital)
- [markdown-for-llm.md](markdown-for-llm.md) — Анатомия Markdown-файла для человека + LLM + RAG: YAML, структура, чанкинг, связи (консолидация 3 исследований)
- [search-mechanics.md](search-mechanics.md) — Как Claude Code, Cursor, Claude Projects и ChatGPT Projects ищут файлы: механики поиска, уровни доступа, практические выводы

- [ai-system-files.md](ai-system-files.md) — AI System Files: карта конфигурационных файлов для AI-ассистентов (CLAUDE.md, AGENTS.md, soul.md), стандартизация AAIF, best practices, архитектура памяти через файлы
- [icm.md](icm.md) — ICM (Van Clief, 2026): оркестрация агентов через файловую структуру, 5 слоёв контекста, stage contracts, reference vs working
- [llm-wiki.md](llm-wiki.md) — LLM Wiki (Karpathy): паттерн персональной вики, поддерживаемой LLM — Ingest/Query/Lint, комьюнити-реализации
- [folder-navigation-files.md](folder-navigation-files.md) — навигационный файл в папке для агента: README.md / index.md / AGENTS.md, Open Knowledge Format, что подгружают среды, замеры, сдвиг к индексу из шапок
- [rag.md](rag.md) — RAG: выбор архитектуры (длинный контекст / пайплайн / агентный поиск), сдвиг 2026 к агентному поиску, Agentic RAG и GraphRAG, реализации (QMD, MemPalace), бенчмарки
- [retrieval-stack.md](retrieval-stack.md) — инженерия retrieval: чанкинг по смысловым границам (заголовки vs длина), semantic entanglement многотемных чанков, эмбеддинги и квантизация, векторные базы, метаданные и стратегии фильтрации, реранкинг
- [lightrag.md](lightrag.md) — LightRAG: облегчённый GraphRAG через LLM-экстракцию сущностей — как работает, найденные дефекты и фиксы, реальная экономика (эмпирика svaib)
- [claude_integrations_gdrive.md](claude_integrations_gdrive.md) — Google Drive + Claude Projects + Cowork: матрица совместимости форматов, зазоры чтения/записи, варианты мостов, целевая архитектура для клиента

- [md-data-systems.md](md-data-systems.md) — **архитектурный синтез**: markdown-native системы знаний для AI — четыре плоскости (содержимое / контекст / права / действия), терминология класса, развилки и проверки
- [permission-aware-retrieval.md](permission-aware-retrieval.md) — как права доступа доезжают до выдачи AI: synced/direct/live, задержка ACL→индекс, чтение ≠ действие, edge cases зрелости

- [skill-graphs/](skill-graphs/) — Skill Graphs (arscontexta): навигация агента по знаниям, progressive disclosure, wikilinks, архитектура контекста. **Вложенная под-папка — крупный блок (7 файлов, свой README)**

**Как файлы связаны:** rag.md (ЧТО выбрать) и retrieval-stack.md (КАК собрать) — пара; измерение результата — [../evals/retrieval-evaluation.md](../evals/retrieval-evaluation.md). agent-memory.md — входная карта; остальные по памяти — углубления (temporal-graphs → Graphiti, практика в temporal-graphs-doronin; agent-memory-dreaming → слои и фоновое обслуживание памяти). context-graphs.md решает свой открытый вопрос темпоральности через temporal-graphs. markdown-for-llm.md (КАК писать) и search-mechanics.md (КАК находят) — пара.

## Связи

- [../prompting/](../prompting/) — как спросить (prompting) vs какую информацию дать (context)
- [../metrics/](../metrics/) — частный случай: как числа доходят до LLM
- [../agents/](../agents/) — память и контекст для агентных систем
- [контракт харнесса](../coding/agent-runtime-contract.md) — доставка контекста, сжатие, восстановление и проверка сохранённых файлов
- [../evals/](../evals/) — как измерять качество retrieval и судей релевантности
