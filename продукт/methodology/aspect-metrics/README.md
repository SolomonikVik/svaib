---
title: Metrics — карта вертикали
updated: 2026-10-22
version: "3.1.0"
---

# Metrics — карта вертикали

Карта управленческого цикла `metrics`: где лежит актуальный канон, что выверено, что под пересмотром, в каком порядке читать файлы перед работой.

## Текущая рамка

Вертикаль помогает пользователю разбирать показатели своего объекта управления. Для CEO это показатели всей компании, для руководителя подразделения — показатели подразделения. Помощник понимает запрос, читает описание метрик, идёт в источник, считает через детерминированный инструмент и даёт управленческий ответ.

## Методология

| Файл | Статус | Роль сейчас |
|---|---|---|
| [README.md](README.md) | — | Эта карта вертикали |
| [architecture.md](architecture.md) | final | Опорный документ вертикали: линия данных, линия анализа, оркестратор, надёжность |
| [metrics-spec.md](metrics-spec.md) | final | Source of truth для формата `business-metrics.md` и `{domain}-metrics.md` |
| [extractor.md](extractor.md) | draft | Вариант сборки местного extractor, если он нужен: probe, привязка к источнику, формат выхода и патологии источников; не обязательный маршрут чтения |
| [use-cases.md](use-cases.md) | draft | Карта вопросов руководителя по семействам с разметкой контуров доверия; вход для дизайна метрик-скилла |

## Skills

Поставляемая часть — `plugin/skills/metrics/values/`:

| Файл | Статус | Роль сейчас |
|---|---|---|
| [SKILL.md](../../plugin/skills/metrics/values/SKILL.md) | final | Инструкция скилла: разбор запроса, чтение описаний метрик, добыча книги, форма ответа |
| [scripts/read_metrics.py](../../plugin/skills/metrics/values/scripts/read_metrics.py) | code | Чтение значений из книги по карте адресов: строка по меткам, ось периодов, единицы, пометки |
| [scripts/calculator.py](../../plugin/skills/metrics/values/scripts/calculator.py) | code | Производные: выполнение плана, отклонение, изменение к периоду, рост к прошлому году |
| [scripts/snapshot.py](../../plugin/skills/metrics/values/scripts/snapshot.py) | code | Кэш снимка книги вне базы клиента, свежесть по дате изменения файла |

Инженерный трек — `dev/skills/aspect-metrics/values/`, к клиенту не едет:

| Файл | Статус | Роль сейчас |
|---|---|---|
| orchestrator-metrics.md | draft | Операционный пайплайн вертикали |
| defects.md | draft | Дефект-лист семантического слоя (30.07): 9 дефектов, 4 категории; вход для правок канона |
| connector-gsheets-mcp.md | draft | История XLSX-коннектора от 30.07; текущий маршрут Google Sheets — структурированное чтение в SKILL |
| l1/runtime/ | code | Наследство серверного контура: раннер, extractor, verifier, catalog, схемы контракта. Контур снят 26.08, код покрыт 173 тестами |

## Формулирование ключевых метрик

[intake/](intake/README.md) — отдельная методологическая папка: исходный промпт и черновой пакет для `metrics-intake`. Инженерная сборка — dev/skills/aspect-metrics/intake/.

## Scaffold

| Файл | Роль сейчас |
|---|---|
| [business-metrics.md](../../plugin/skills/space/scaffold/templates/root/00_компания/00_показатели/ключевые-показатели.md) | Уникальный company-level шаблон базового файла метрик, собран по `metrics-spec.md` |
| [domain-metrics.md](../../plugin/skills/space/scaffold/templates/aspects/00_показатели/показатели-направления.md) | Шаблон функционального domain-файла метрик |
| [README.md](../../plugin/skills/space/scaffold/templates/aspects/00_показатели/README.md) | Карта metrics-aspect |
| [source/README.md](../../plugin/skills/space/scaffold/templates/aspects/00_показатели/источники/README.md) | Краткий README папки источников клиента |
| [extractors/README.md](../../plugin/skills/space/scaffold/templates/aspects/00_показатели/extractors/README.md) | Краткий README папки per-client extractor'ов |

## Правило обновления карты

При изменении любого файла вертикали `metrics` нужно обновить эту карту, если изменилась:
- роль файла;
- статус (`draft` / `review` / `final`);
- порядок чтения;
- связь с другими файлами;
- место файла в процессе доставки клиенту.

README не дублирует содержание файлов, а фиксирует навигацию: чему верить, что читать, что под пересмотром.
