# Отчёт качества и НФТ

Владелец: Швайковский С. А. · Обновлён на cp4 (2026-12-15)

## 1. Паспорт

| | |
|---|---|
| Версия / тег | cp3 (MVP + CD); измерения НФТ — на этой же версии |
| Commit SHA | `3368b0b83bd6` (merge PR #2 в `main`) |
| Образ | `ghcr.io/siriusisme/metacheck:3368b0b83bd6` (linux/amd64 + linux/arm64) |
| CI/CD-прогон | https://github.com/SiriusIsMe/metacheck/actions/runs/49546393591 (CI, publish, deploy — success после исправления секретов, см. §6) |
| Дата / исполнитель | 2026-12-15 / Швайковский С. А. |
| Стенд (СТЕНД-1) | MacBook Air M1, 8 ГБ, macOS, Docker Desktop; compose-проект `metacheck-test`; `app` и `db` ограничены 1 vCPU / 512 МБ; PostgreSQL 16. Клиент нагрузки — тот же ноутбук (Python в conda под Rosetta, поэтому в JSON указано `Darwin x86_64`) |

## 2. Статический контроль и тесты (CI)

| Проверка | Порог | Результат | Доказательство |
|---|---|---|---|
| ruff format / ruff check | 0 | 0 | job `format · lint · types · contract` (run 49546393591) |
| mypy --strict (src) | 0 | 0 | тот же job |
| OpenAPI актуален | совпадает | совпадает | тот же job |
| Тесты unit / integration / e2e | 100 % зелёные, 0 skip | 63 / 8 / 12, всего 83, 0 skip | job `tests · coverage gates`, артефакт `test-reports/junit.xml` |
| Покрытие строк, весь код | ≥ 70 % | 99 % | `test-reports/coverage.xml` |
| Покрытие `domain/` | ≥ 80 % | 100 % | лог job `tests · coverage gates` |
| Сложность (C90 ≤ 15) | 0 нарушений | 0 | job `format · lint · …` |
| gitleaks | 0 | 0 | job `secrets · SAST · dependencies` |
| bandit (medium+) | 0 | 0 | артефакт `security-reports/bandit.txt` |
| pip-audit | 0 | 0 | `security-reports/pip-audit.txt` |
| trivy (образ), critical/high | 0 без триажа | 0 после исправления (см. ниже) | job `build image · scan` |

**Триаж trivy (PR #2).** Первый прогон нашёл 9 HIGH в системных пакетах Debian 13 базового образа `python:3.12-slim`: glibc (CVE-2026-136270), OpenSSL (CVE-2026-107494, CVE-2026-124709), zstd (CVE-2026-124851). Код сервиса и Python-зависимости не затронуты. Для всех находок есть исправленные версии пакетов → в `Dockerfile` добавлено `apt-get upgrade` при сборке; повторное сканирование — 0 critical/high. Решение: исправить, а не подавлять.

## 3. Проверенные требования (поведение)

| Требование | Тесты | Статус |
|---|---|---|
| US-001 AC-001…004 | `test_at001_upload_and_report`, `test_at003_*`, `test_upload_validation`, `test_foreign_objects_are_not_found` | PASS (CI run 49546393591) |
| US-002 AC-001…004 | `test_at001_upload_and_report`, `test_report_and_diff_conflicts`, `test_at004_access_isolation` | PASS (CI) |
| US-003 AC-001…003 | `test_at002_reupload_and_diff`, `test_report_and_diff_conflicts`, `test_compare_issues_on_demo_versions` | PASS (CI) |
| US-004 AC-001…003 | `test_r08_*`, `test_second_version_diff_and_forbidden_change` | PASS (CI) |
| Правила R01–R09 | `tests/unit/test_rules.py`, `tests/unit/test_parsing_diff_status.py` | PASS (CI) |
| Основной сценарий на стенде | `scripts/smoke.py` после деплоя и вручную (2026-12-15 18:02) — `SMOKE PASS`, 16 проблем, сводка 12/4 | PASS |

## 4. НФТ

| NFR | Цель | Получено | Метод / параметры | Сырые данные | Статус |
|---|---|---|---|---|---|
| NFR-001 | p95 ≤ 300 мс, ошибок < 1 % при 20 rps / 120 с | **p95 = 15,1 мс**, p50 12,9, p99 16,6, max 155,8; 2 400 запросов, 20,0 rps, **ошибок 0 %** | `loadtest.py --rps 20 --duration 120`, прогрев 10 с, СТЕНД-1 | `results/loadtest-20261215-181212.json` | PASS |
| NFR-002 | 5 000 строк ≤ 10 с | **2,10 с** (27 000+ найденных проблем) | тот же прогон, `check_seconds` | тот же файл | PASS |
| NFR-003 | 100 % матрицы доступа → 404 / 401 | 100 % | e2e + integration | junit.xml | PASS |
| NFR-004 | 503 при недоступной БД; восстановление; 500 без стека; failed после рестарта | `db` остановлена → `/ready` **503 db_unavailable**; `db` запущена → через 10 с **200 ready**; остальное — автотесты | ПСИ AT-006, 2026-12-15 18:17 | протокол ПСИ | PASS |
| NFR-005 | request_id во всех логах и ответах; /metrics | JSON-логи с `request_id`, `route`, `status`, `duration_ms` (`docker compose logs app`); тело ошибки 503 содержит `request_id` | автотесты + логи стенда | протокол ПСИ AT-006 | PASS |
| NFR-006 | 413 / 422 по лимитам; ≤ 1 vCPU / 512 МБ | автотесты зелёные; под нагрузкой 20 rps: `app` **15 % CPU, 120,5 МБ / 512 МБ (23,5 %)**, `db` **2 % CPU, 41,5 МБ / 512 МБ** | `docker stats --no-stream` во время повтора 20 rps / 60 с | `results/loadtest-20261215-181405.json` + вывод ниже | PASS |
| NFR-007 | restore ≤ 5 мин, строки совпадают | backup **0,5 с** (279 587 байт); после `TRUNCATE` — 0 строк; restore **0,5 с**, **integrity OK** (5 / 5 / 5 / 27 064) | `backup.py backup` → `TRUNCATE` → `restore` | протокол ПСИ AT-008 | PASS |
| NFR-008 | чистый checkout → одна команда; macOS arm64 и Windows | macOS arm64: `docker compose up --build` + smoke PASS (автор); стенд CD поднят из образа GHCR; Windows — ⟨AT-007⟩ | AT-007 | ⟨протокол AT-007⟩ | PLAN (запуск другим человеком) |
| NFR-009 | см. §2 | выполнено | CI | §2 | PASS |
| NFR-010 | см. §2 | выполнено после триажа trivy | CI | §2 | PASS |

Вывод `docker stats --no-stream` (2026-12-15, во время нагрузки 20 rps):

```
NAME                   CPU %     MEM USAGE / LIMIT   MEM %
metacheck-test-app-1   15.00%    120.5MiB / 512MiB   23.53%
metacheck-test-db-1    2.03%     41.51MiB / 512MiB   8.11%
```

## 5. Предварительные измерения (среда разработки, не СТЕНД-1)

2026-12-11; Linux x86_64, 2 CPU, без Docker: тесты 83 passed, покрытие 99 %; 20 rps / 15 с — p95 ≈ 13 мс; 5 000 строк — ≈ 1,3 с. Оставлено для сравнения; в статусы не входит.

## 6. Инциденты поставки и их разбор

| Дата | Что случилось | Причина | Исправление |
|---|---|---|---|
| 2026-12-15 | PR #2: job `build image · scan` failed | 9 HIGH в пакетах базового образа | `apt-get upgrade` в Dockerfile (§2) |
| 2026-12-15 | Первый deploy failed: smoke → 401 | Секреты были созданы в окружении с неверным именем; job `environment: test` получил пустые значения, сервис стартовал с токеном по умолчанию. Автооткат не выполнялся: предыдущей версии не было (`current: None`) | Секреты перенесены в окружение `test`, стенд пересоздан (`down -v`), повторный deploy — success |

## 7. Известные дефекты и ограничения
См. [CHANGELOG](../../CHANGELOG.md#известные-ограничения).
