# Отчёт качества и НФТ

Владелец: Швайковский С. А. · Обновляется на cp3 и cp4

> **Как заполнять.** Поля `⟨…⟩` заполняются фактическими значениями после прогона (SHA, ссылки на CI, результаты стенда). Статус `PASS` ставится только по факту измерения со ссылкой на сырой результат. Значения из раздела «Предварительные измерения» получены в среде разработки и **не заменяют** измерения на СТЕНД-1.

## 1. Паспорт

| | |
|---|---|
| Версия / тег | ⟨cp3 / cp4⟩ |
| Commit SHA | ⟨sha⟩ |
| Образ | `ghcr.io/⟨owner⟩/metacheck:⟨sha12⟩`, digest ⟨sha256:…⟩ |
| CI-прогон | ⟨ссылка на Actions run⟩ |
| Дата / исполнитель | ⟨дата⟩ / Швайковский С. А. |

## 2. Статический контроль и тесты (CI)

| Проверка | Порог | Результат | Доказательство |
|---|---|---|---|
| ruff format / ruff check | 0 | ⟨0⟩ | job `lint` ⟨ссылка⟩ |
| mypy --strict (src) | 0 | ⟨0⟩ | job `lint` |
| OpenAPI актуален | совпадает | ⟨ok⟩ | job `lint` |
| Тесты: unit / integration / e2e | 100 % зелёные, 0 skip | ⟨63 / 8 / 12, всего 83⟩ | артефакт `test-reports/junit.xml` |
| Покрытие строк, весь код | ≥ 70 % | ⟨99 %⟩ | `test-reports/coverage.xml` |
| Покрытие `domain/` | ≥ 80 % | ⟨100 %⟩ | лог job `test` |
| Сложность (C90 ≤ 15) | 0 нарушений | ⟨0⟩ | job `lint` |
| gitleaks | 0 | ⟨0⟩ | job `security` |
| bandit (medium+) | 0 | ⟨0⟩ | артефакт `security-reports/bandit.txt` |
| pip-audit | 0 известных уязвимостей | ⟨0⟩ | `security-reports/pip-audit.txt` |
| trivy (образ), critical/high | 0 без триажа | ⟨…⟩ | job `image` |

Если trivy находит уязвимость в базовом образе без исправления — она отфильтровывается `--ignore-unfixed`; применимые находки с исправлением блокируют релиз (обновление базового образа / зависимости).

## 3. Проверенные требования (поведение)

| Требование | Тесты | Статус |
|---|---|---|
| US-001 AC-001…004 | `test_at001_upload_and_report`, `test_at003_*`, `test_upload_validation`, `test_foreign_objects_are_not_found` | ⟨PASS, CI ⟨ссылка⟩⟩ |
| US-002 AC-001…004 | `test_at001_upload_and_report`, `test_report_and_diff_conflicts`, `test_at004_access_isolation` | ⟨PASS⟩ |
| US-003 AC-001…003 | `test_at002_reupload_and_diff`, `test_report_and_diff_conflicts`, `test_compare_issues_on_demo_versions` | ⟨PASS⟩ |
| US-004 AC-001…003 | `test_r08_*`, `test_second_version_diff_and_forbidden_change` | ⟨PASS⟩ |
| Правила R01–R09 | `tests/unit/test_rules.py`, `tests/unit/test_parsing_diff_status.py` | ⟨PASS⟩ |

## 4. НФТ

| NFR | Цель | Получено | Метод / параметры стенда | Сырые данные | Статус |
|---|---|---|---|---|---|
| NFR-001 | p95 ≤ 300 мс, ошибок < 1 % при 20 rps | ⟨p95 = … мс, ошибок …⟩ | `loadtest.py --rps 20 --duration 120`, СТЕНД-1 | `results/loadtest-⟨…⟩.json` | ⟨PASS/FAIL⟩ |
| NFR-002 | 5 000 строк ≤ 10 с | ⟨… с⟩ | тот же прогон, `check_seconds` | тот же файл | ⟨…⟩ |
| NFR-003 | 100 % матрицы доступа → 404 / 401 | ⟨PASS⟩ | e2e + integration | junit.xml | ⟨PASS⟩ |
| NFR-004 | 503 при недоступной БД ≤ 6 с; failed после рестарта; 500 без стека | ⟨…⟩ | автотесты + ПСИ AT-006 (остановка `db`) | junit.xml, протокол ПСИ | ⟨…⟩ |
| NFR-005 | request_id во всех логах и ответах; /metrics | ⟨…⟩ | автотесты + `docker compose logs app` | протокол ПСИ AT-006 | ⟨…⟩ |
| NFR-006 | 413 / 422 по лимитам; контейнер ≤ 1 vCPU / 512 МБ | ⟨…⟩ | автотесты + `docker stats` во время PERF-01 | ⟨скрин/вывод `docker stats`⟩ | ⟨…⟩ |
| NFR-007 | restore ≤ 5 мин, строки совпадают | ⟨… с, integrity OK⟩ | `backup.py backup` → `restore` | вывод скрипта в протоколе AT-008 | ⟨…⟩ |
| NFR-008 | чистый checkout → одна команда ≤ 10 мин; macOS arm64 и Windows | ⟨…⟩ | AT-007, запуск другим человеком | протокол AT-007 | ⟨…⟩ |
| NFR-009 | см. раздел 2 | ⟨…⟩ | CI | раздел 2 | ⟨…⟩ |
| NFR-010 | см. раздел 2 | ⟨…⟩ | CI | раздел 2 | ⟨…⟩ |

## 5. Предварительные измерения (среда разработки, не СТЕНД-1)

Дата 2026-12-11; Linux x86_64, 2 CPU, PostgreSQL 16 локально, uvicorn без ограничений ресурсов, без Docker. Нужны для оценки запаса; в статусы НФТ не входят.

| Что | Результат |
|---|---|
| Тесты | 83 passed (unit 63, integration 8, e2e 12); покрытие 99 % (domain 100 %) |
| Статические проверки | ruff 0, mypy --strict 0, bandit 0, pip-audit — уязвимостей не найдено |
| PERF-01 (20 rps, 15 с) | p50 ≈ 10 мс, p95 ≈ 13 мс, ошибок 0 % |
| PERF-02 (5 000 строк, 27 000 проблем) | ≈ 1,3 с от начала обработки до `done` (после перехода на пакетную вставку; до оптимизации — 8–12 с) |

## 6. Известные дефекты и ограничения
См. [CHANGELOG](../../CHANGELOG.md#известные-ограничения).
