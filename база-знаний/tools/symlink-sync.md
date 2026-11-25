---
title: "Симлинки не переносятся синхронизацией: канон в облаке, ссылки — локально на устройстве"
status: processed
added: 2026-11-10
updated: 2026-11-10
review_by: 2027-02-10
tags: [symlink, google-drive, sync, windows, git, rclone]
publish: false
---

# Симлинки при синхронизации файлов

## Кратко

Симлинк (а также junction и alias macOS) не переживает ни один способ доставки дерева файлов между устройствами: клиенты Google Drive, git на Windows, zip, rclone. Правило: синхронизируются реальные файлы в одном каноническом месте; ссылки на него создаёт установщик локально на каждом устройстве — `ln -s` на Linux/macOS, `mklink /J` на Windows.

## Проверено исполнением (Linux, 2026-11-10)

- **git в Windows-режиме** (`core.symlinks=false` — умолчание Git for Windows без Dev Mode): симлинк чекается обычным текстовым файлом, внутри которого путь цели. N симлинков в репо = N битых файлов на Windows-клоне.
- **rclone** (типичный Linux-клиент Google Drive): симлинк пропускается — `Can't follow symlink without -L/--copy-links`; папка-ссылка в приёмник не попадает вовсе, реальные файлы копируются.
- **zip без `-y`**: разыменовывает — в архив уходит содержимое цели, при распаковке возникает дубликат реальной папки.
- GNU `cp -r`, наоборот, ссылку сохраняет — поведение копирования зависит от инструмента, полагаться нельзя.

## По документации (не проверено исполнением)

- Drive for Desktop (Windows/macOS): симлинки и алиасы не обходит — битый файл-указатель либо ошибки синка; junction может зали́ться разыменованно, но изменения в цели потом не отслеживает.
- Симлинки, созданные в WSL на NTFS-диске, — LX-симлинки: Win32-приложения их не читают.
- Веб- и мобильный Drive симлинков не содержат в принципе.

## Правило переноса

1. Канон — реальные файлы в одном месте внутри синхронизируемого дерева. Только он уезжает в облако.
2. Ссылку на канон создаёт скрипт установки на каждом устройстве: Linux/macOS — `ln -s`, Windows — `mklink /J target link` (junction: без прав администратора и без Dev Mode).
3. Симлинк никогда не кладётся в синхронизируемую папку.

Опасный сценарий — разыменование при заливке (zip, junction, старый Backup and Sync): в облаке возникает вторая реальная копия, на других устройствах она молча расходится с каноном.

## Связанные файлы

- [claude_integrations_gdrive.md](../context/claude_integrations_gdrive.md) — Google Drive как канал интеграции Claude: форматы и зазоры чтения/записи
- [!plugins.md](../plugins/!plugins.md) — тот же принцип при доставке плагинов: симлинки копируются при установке

## Источники

- [Drive for Desktop symlink sync issues — workspaceforensics](https://workspaceforensics.com/google-drive-manual/drive-sync-connection-errors/google-drive-symlink-sync-issues)
- [Symlinks inside Google Drive folder throw sync errors — Google Support](https://support.google.com/drive/thread/130708842/symbolic-links-indside-the-google-drive-folder-throw-sync-errors-in-google-drive-for-dekstop)
- [Git for Windows creates plain text files instead of symlinks — Stack Overflow](https://stackoverflow.com/questions/5917249)
- [mklink — Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/mklink)
- [Why Windows can't follow WSL symlinks — Trail of Bits](https://blog.trailofbits.com/2024/02/12/why-windows-cant-follow-wsl-symlinks)
