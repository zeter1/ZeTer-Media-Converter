# ZeTer Media Converter 3.3.6 — отчёт проверки 17.12.2026

## Резервная копия и исходная точка
- Git: существующая папка .git не является рабочим репозиторием; сравнение с резервной копией.
- Baseline 3.3.5: static PASS, 35 тестов PASS, 4 GUI пропущены штатным режимом discovery.
- RED: 7 целевых сценариев не проходили: 4 FAIL, 3 ERROR (отсутствие нового API/чистого stdout).
- GREEN: 14 новых тестов; все проходят. Старые тесты и исходные ограничения сохранены.

## Итоговые проверки
- unittest discovery: 53 сценария, 49 PASS, 4 штатных GUI skip, 0 FAIL/ERROR; 15.975 s.
- Tkinter --gui: 10 PASS (6 общих повторно + 4 оконных); 2.045 s.
- Уникально: 53/53 PASS, включая GUI. Дополнительно legacy LAME fallback и MP4 merge smoke PASS (через совместимый импорт в тестовом процессе, изолированные временные данные).
- verify_project.py: compileall, 149 методов публичного converter, version 3.3.6, актуальные CODE_MAP/CODE_INDEX, 41 исходный Python-файл, идентичный runtime SHA-256 prefix 94406de393dd.
- FFprobe: 12 параллельных реальных вызовов (4 workers), валидный отдельный JSON.
- MP3 timeline: искусственный реальный разрыв PTS, восстановление длительности, декодирование и проверка звука до и после разрыва и тишины в разрыве; отрицательная проверка повторно неверной длительности сохраняет прежний MP3.
- RAM: полный путь папки при моделируемом остатке 600 МиБ — 1 активный worker; при 8 ГиБ — лимит 4 и фактический параллелизм >=2.
- Concat: 60 реальных MP3-сегментов — измеренное накопление padding соответствует прогнозу; 600 элементов — точная длительность после перекодирования; интеграционный тест 300 элементов выбирает transcode_preflight без предварительной copy-склейки и публикует только проверенный результат.
- Cancel/timeout: реальные subprocess завершены, active_processes/process_contexts очищены.
- Video: copy, normalized, limit/group split, long source, rollback, queue + diagnostics integrity PASS.
- LAME: совместимый fallback, ошибочный fallback, неверная длительность и markdown-report PASS.
- Сохранность: SHA-256 166 исходных файлов активной папки «Логи проблем» совпадает с backup; 0 изменённых, 0 отсутствующих.

## Неизменные контракты
CONCAT_DURATION_TOLERANCE_RATIO=0.005; CONCAT_DURATION_TOLERANCE_SECONDS=5.0; CONCAT_DURATION_TOLERANCE_MAX_SECONDS=15.0; MP3_FRAME_SAMPLES=1152; SPLIT_MAX_OVERAGE_SECONDS=0.005. Лимит частей 10 часов, порядок файлов, атомарная публикация и резервирование предыдущих MP3 сохранены.

## Ограничения
Оригинальные проблемные медиа от 14.12.2026 недоступны; не выполнялась повторная обработка 4103 исходных видео. Полноразмерное эксплуатационное измерение скорости и пикового RAM не проведено; бюджет памяти и прогноз MP3 padding являются эвристиками, финальная проверка длительности не ослаблена. Разрывы PTS заполняются тишиной, а не реконструкцией отсутствующего звука. Адаптация ограничивает параллельные аудиозадачи, не внутреннее число потоков каждого FFmpeg. Старый scratch diagnostics_v3_test.py не запускался отдельно из-за привязки к прежнему монолитному launcher; текущие диагностические проверки входят в современный набор и smoke. EXE не собирался; обновлены исходники.

## Release checkout
The clean checkout passed 49 headless tests (4 GUI-only tests skipped in discovery); synthetic fixtures are generated locally, with no production media or logs in Git. Source hash differences between workspaces may reflect CRLF/LF normalization.
