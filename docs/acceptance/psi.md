# Программа и методика приёмочных испытаний (ПСИ) MetaCheck

Владелец: Швайковский С. А. · Статус: программа — утверждена; протокол — заполняется на cp4

## 1. Паспорт прогона

| Поле | Значение |
|---|---|
| Версия / commit | cp3 / `3368b0b83bd6` |
| Образ | `ghcr.io/siriusisme/metacheck:3368b0b83bd6` (linux/arm64 на стенде), `postgres:16-alpine` |
| Исполнитель | Швайковский С. А. |
| Дата | 2026-12-15 |
| Среда | СТЕНД-1: MacBook Air M1, 8 ГБ, macOS, Docker Desktop; compose-проект `metacheck-test`, порт 8080; развёрнут CD (run 49546393591) |
| Конфигурация | Секреты окружения GitHub `test` (`TEST_POSTGRES_PASSWORD`, `TEST_API_TOKENS`, `TEST_SMOKE_TOKEN`) — значения не приводятся |
| Зависимости | Внешних нет |

## 2. Подготовка

1. Чистый клон: `git clone <repo> && cd metacheck && git checkout cp4`.
2. `cp .env.example .env` (Windows PowerShell: `Copy-Item .env.example .env`).
3. `docker compose up --build -d` — поднимает `db`, применяет миграции (`migrate`), запускает `app`.
4. Готовность: `python scripts/smoke.py --url http://localhost:8000 --token dev-token` → `SMOKE PASS`.
5. Роли: `dev-token` — пользователь **demo**, `other-token` — пользователь **other** (чужой).
6. Восстановление исходного состояния после испытаний: `docker compose down -v`.

Ниже `U=http://localhost:8000/api/v1`, `A="Authorization: Bearer dev-token"`, `B="Authorization: Bearer other-token"`. Команды — bash/zsh; в PowerShell используйте `curl.exe` и `$env:…`.

## 3. Приёмочные сценарии

### AT-001. Загрузка и отчёт (US-001 AC-001, US-002 AC-001/002; NFR-002)
**Цель:** первая проверка выгрузки даёт ожидаемый отчёт. **Предусловия:** сервис готов.
1. `curl -s -H "$A" -H "Content-Type: application/json" -d '{"name":"ПСИ"}' $U/datasets` → **201**, запомнить `id` = DS.
2. `curl -s -H "$A" -F file=@tests/data/catalog_v1.csv $U/datasets/$DS/versions` → **202**, `number: 1`, `status: pending`; запомнить `run_id` = R1, `id` = V1.
3. `curl -s -H "$A" $U/runs/$R1` → `status: done`, `summary.errors = 12`, `summary.warnings = 4`, `total_rows = 5`.
4. `curl -s -H "$A" $U/runs/$R1/report` → 16 проблем; у `ZZ-1002` — `R05` с текстом «ожидается 'Yerevan'».
5. `curl -s -H "$A" "$U/runs/$R1/report?format=csv"` → первая строка `row_number,sku,field,rule,severity,message`.
**Cleanup:** не требуется (данные используются в AT-002).

### AT-002. Повторная загрузка, сравнение, запрещённые изменения (US-003, US-004)
1. `curl -s -H "$A" -F file=@tests/data/catalog_v2.csv $U/datasets/$DS/versions` → **202**, `number: 2`; `id` = V2.
2. `curl -s -H "$A" $U/versions/$V2/diff` → `counts = {fixed: 4, remaining: 12, new: 2}`; в `fixed` есть `ZZ-1002/R05`, `ZZ-1003/R07`; в `new` — `ZZ-1005/R08` поле `price` («'389000' -> '1'»).
3. `curl -s -H "$A" $U/datasets/$DS` → версии `[1, 2]`, обе `done`.

### AT-003. Некорректные файлы (US-001 AC-002/003; NFR-006)
1. Файл без столбцов: `printf 'sku,name\nA1,x\n' > /tmp/bad.csv; curl -s -H "$A" -F file=@/tmp/bad.csv $U/datasets/$DS/versions` → **422**, `error.code = missing_columns`, есть `request_id`.
2. Файл > 5 МБ: `python -c "open('/tmp/big.csv','wb').write(b'x'*6_000_000)"; curl -s -o /dev/null -w "%{http_code}" -H "$A" -F file=@/tmp/big.csv $U/datasets/$DS/versions` → **413**.
3. `curl -s -H "$A" $U/datasets/$DS` → число версий не изменилось (2).

### AT-004. Изоляция данных (NFR-003; US-002 AC-004)
1. С токеном `other`: `curl -s -w " %{http_code}" -H "$B" $U/runs/$R1/report`, а также `$U/datasets/$DS`, `$U/runs/$R1`, `$U/versions/$V2/diff` → везде **404**, в теле нет `ZZ-`.

### AT-005. Аутентификация
1. `curl -s -w " %{http_code}" -d '{"name":"x"}' -H "Content-Type: application/json" $U/datasets` → **401** `unauthorized`.
2. То же с `-H "Authorization: Bearer wrong"` → **401**.

### AT-006. Наблюдаемость и отказ БД (NFR-004, NFR-005)
1. `curl -si -H "X-Request-ID: psi-006" -H "$A" $U/runs/$R1 | grep -i x-request-id` → `psi-006`.
2. `docker compose logs app | grep psi-006` → JSON-строка с `"request_id": "psi-006"`, `route`, `status`, `duration_ms`; содержимого CSV и токенов в логе нет.
3. `curl -s http://localhost:8000/metrics` → есть `metacheck_http_requests_total`, `metacheck_check_runs_total{status="done"}`.
4. `docker compose stop db`; `curl -s -w " %{http_code}" http://localhost:8000/ready` → **503** `db_unavailable` (≤ 6 с); `curl -s -w " %{http_code}" -H "$A" $U/runs/$R1` → **500** `internal_error` без стека.
5. `docker compose start db`; через ≤ 15 с `/ready` → **200**.

### AT-007. Воспроизводимый запуск другим человеком (NFR-008)
1. Другой человек на своём компьютере (желательно Windows) выполняет раздел 2 только по README, без подсказок автора.
2. Ожидание: `SMOKE PASS`, затраченное время ≤ 10 мин (без учёта установки Docker).

### AT-008. Резервное копирование и восстановление (NFR-007)
Выполняется на стенде CD (`DEPLOY_PROJECT=metacheck-test`) или локально (`DEPLOY_PROJECT=metacheck`).
1. `python scripts/backup.py backup` → файл `backups/metacheck-*.dump`, выведено число строк по таблицам.
2. Удалить данные: `docker compose -p <project> exec -T db psql -U metacheck -c "TRUNCATE datasets CASCADE"`; `python scripts/backup.py counts` → нули.
3. `python scripts/backup.py restore backups/<файл>.dump` → `integrity OK`, время ≤ 300 с.
4. Отчёт AT-001 снова доступен.

### AT-009. Доставка и откат (раздел 12 регламента)
1. Push в `main` → workflow `ci-cd`: все job зелёные, job `deploy` — `SMOKE PASS`, журнал `deploy-journal` содержит `deploy … success`.
2–3. rollback на предыдущую версию и обратно | 2-й deploy `39a8cd515af2` — success (18:33); workflow rollback → `/health` version `3368b0b83bd6`, журнал `rollback … success` (18:37:49); повторный rollback → version `39a8cd515af2` | PASS | `~/.metacheck-deploy/journal.jsonl`, Actions → rollback | — |

## 4. Протокол испытаний

| AT | Шаг | Ожидание | Факт | Статус | Доказательство | Дефект |
|---|---|---|---|---|---|---|
| AT-001 | 1–5 | 201 / 202 / done 12+4 / 16 проблем / CSV | Стенд: `smoke.py --url :8080` → `SMOKE PASS: 16 проблем, сводка errors 12, warnings 4` (18:02); шаги 1–5 полностью — `test_at001_upload_and_report` | PASS | вывод smoke (2026-12-15 18:02); CI run 49546393591, junit.xml | — |
| AT-002 | 1–3 | diff 4/12/2, R08 price | `test_at002_reupload_and_diff` | PASS (авто) | CI run 49546393591 | — |
| AT-003 | 1–3 | 422 missing_columns, 413, версий не прибавилось | `test_at003_invalid_file`, `test_at003_file_too_large`, `test_upload_validation` | PASS (авто) | CI run 49546393591 | — |
| AT-004 | 1 | 404 без данных | `test_at004_access_isolation` | PASS (авто) | CI | — |
| AT-005 | 1–2 | 401 | Стенд: запрос с неверным токеном → `401 unauthorized` (smoke, 18:01); `test_at005_auth_required[*]` | PASS | вывод smoke; CI | — |
| AT-006 | 1–3 | request_id в заголовке и логе; /metrics | Стенд: JSON-логи `app` содержат `request_id`, `route`, `status`, `duration_ms`; тело ошибки содержит `request_id` | PASS | `docker compose -p metacheck-test logs app` | — |
| AT-006 | 4–5 | 503 при остановленной БД, затем 200 | `stop db` → `/ready` = `503 db_unavailable`; `start db` + 10 с → `200 ready` | PASS | вывод curl (2026-12-15 18:17) | — |
| AT-007 | 1–2 | Запуск другим человеком ≤ 10 мин | ⟨исполнитель, ОС, время, результат⟩ | ⟨PASS/FAIL⟩ | ⟨скриншот SMOKE PASS⟩ | |
| AT-008 | 1–4 | backup → TRUNCATE → restore ≤ 300 с, integrity OK | backup 0,5 с (5 / 5 / 5 / 27 064 строк); после TRUNCATE — 0; restore 0,5 с, `integrity OK` | PASS | вывод `scripts/backup.py` (2026-12-15 18:14–18:16) | — |
| AT-009 | 1 | CI/CD зелёный, deploy + smoke | run 49546393591: CI, publish, deploy — success (после исправления окружения секретов) | PASS | Actions, артефакт `deploy-journal` | Первый deploy failed (401, пустые секреты) — исправлено, см. report.md §6 |
| AT-009 | 2–3 | rollback на предыдущую версию и обратно | ⟨после второго деплоя (PR #3)⟩ | ⟨PASS/FAIL⟩ | ⟨run rollback⟩ | |

**Пробный прогон основного сценария (cp3):** выполнен на стенде 2026-12-15 (smoke после CD и вручную) — PASS.

## 5. Заключение

| | |
|---|---|
| Пройдено | 8 из 9: AT-001…AT-006, AT-008, AT-009 |
| Не пройдено / заблокировано | AT-007 — ⟨запуск другим человеком, выполняется до защиты⟩ |
| Исключения (WAIVED) | нет |
| Оставшиеся риски | Один экземпляр `app` (ADR-003); стенд доступен при включённом ноутбуке (ADR-004) |
| Решение | ⟨Релиз-кандидат готов после AT-007 и AT-009⟩ |
