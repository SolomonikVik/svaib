---
title: "Инвентаризация скиллов в репозитории svaib — 2026-11-06"
created: 2026-11-06
scope: dev
type: research
owner: erik
---

# Инвентаризация скиллов в репозитории svaib

Снимок того, где и как жили скиллы в монорепозитории на 2026-11-06, — основание раздела «что чиним» [направления](../direction.md#1-что-чиним). Собрано скаутом по диску; числа — на дату снимка.

## Где лежат скиллы

| Место | Сколько | Что |
|---|---|---|
| `.claude/skills/` | 28 | Кастомные скиллы svaib: служебные (`accountant`, `sign-pdf`, `release`, `plugin-release`, `close-session`, `session-transcript`, `macwhisper-transcript`, `meeting-schedule`, `svaib-clients`); ридеры; ревью (`drama-gap-review`, `gemba`, `openrouter-review`, `viktor-product-review`); фабрики (`skill-factory-v`, `skill-factory-e`, `spec-file-folder-factory`); тексты (`doc-style`, `uproshchatel`, `viktor-*`, `weekly-planning`, `knowledge-research`) |
| `.claude/commands/` | 8 | Режимы `svaib-*` |
| `.agents/skills/` | 33 | 20 симлинков на `.claude/skills/*`, 8 обёрток `svaib-*` с `agents/openai.yaml`, 5 обёрток-копий «файл-источник главнее». Нет `plugin-release` и `sign-pdf` |
| `product/plugin/skills/` | 22 | Вендорские в 8 разделах; в исходниках иерархия, в пакете плоско (`rhythm/meeting-agenda` → `rhythm-meeting-agenda`) |
| `dev/skills/` | — | Инженерные треки с «живыми» `SKILL.md` кандидатов: `c2`, `candidate`, `v2`–`v4`, снимки в `revisions/` и `_inbox/` |
| `dev/_plugin-release/` | 10 сборок | По 19–20 скиллов в каждой |
| Прочее | — | `_private/erik/calendar-skill-viktor`, `dev/bb-workplace/skills/`, `dev/screen/pilot/bb/skills/`, серверный плагин `dev/saas/agent-harness/image/plugin/skills/metrics-analysis-server`, снимки в `dev/saas/gateway/reviews/`, копия репозитория `.worktrees/files-store/` |
| Клиенты | — | Старые `.claude/skills` под прежними именами (`agenda`, `meeting-analysis*`, `metrics-analysis`, `scaffold-align`) вперемешку с собственными (`tldv-import`, `plaud-transcript`, `transcript-enhance`, `telegram`); копии плагина в паспортах метрик |

Около 200 снимков `SKILL.md` вне `dev/evals/` засоряют поиск. Механизма уровней вендор / компания / человек на диске нет: есть только поле `custom_skills: []` в `.svaib/space.json`.

## Списки скиллов

Ни один список не полный, между собой они не сверяются:

1. [Каталог продукта](../../../skills-catalog.md) — портфель по ракурсам; роли, `space`, `tools` и `onboarding` сознательно не входят.
2. [README пакета](../../../plugin/skills/README.md) — что упаковано.
3. `dev/plugin-builder/profiles/svaib-plugin/manifest.txt` — что собирается; состав задаётся вручную.
4. Реестр инструментария — устарел: числит удалённые `agenda`, `meeting-analysis*`, `metrics-analysis` и другие, не знает `plugin-release`.
5. `package_skills` в `.svaib/space.json` — 9 скиллов против 20 в плагине.

## Признаки бардака

- **Поколения имён одного скилла:**
  - повестка — `agenda` / `meeting-agenda` / `rhythm-meeting-agenda`;
  - разбор встречи — `meeting-analysis`, `-v3`, `-beta`, `-beta2`, `-old` и `rhythm-meeting-debrief`;
  - метрики — `metrics-analysis`, `metrics-analysis-server`, `metrics-values`.
- **Живые дубли одного `name`** в `dev/skills/*/c2` и в плагине, копии расходятся: `team-unit-review/c2` отличается в 4 файлах.
- **Префиксы смешивают оси:** `svaib-` — режим, `viktor-` — владелец, `-v` / `-e` — автор фабрики, `rhythm-` / `space-` — раздел.
- **Режимы в трёх формах:** команда `.claude/commands/svaib-*`, обёртка Codex и скилл (`svaib-clients`).
- **`name` не совпадает с папкой** в треках и личных скиллах (`calendar-skill-viktor` → `calendar`, `meeting-agenda/v3` → `agenda`).
- **Открытый с 2026-07-30 вопрос** «что считать установленным скиллом» — гигиена инвентаря.
