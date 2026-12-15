# Программа и методика приёмочных испытаний (ПСИ) MetaCheck

Владелец: Швайковский С. А. · Статус: программа — утверждена; протокол — заполняется на cp4

## 1. Паспорт прогона

| Поле | Значение |
|---|---|
| Версия / commit | ⟨тег cp4⟩ / ⟨sha⟩ |
| Образ | `ghcr.io/⟨owner⟩/metacheck:⟨sha12⟩` (digest ⟨…⟩), `postgres:16-alpine` |
| Исполнитель | ⟨ФИО⟩ |
| Дата | ⟨дата⟩ |
| Среда | ⟨MacBook M1, macOS …, Docker Desktop …, 8 ГБ RAM⟩ — СТЕНД-1 |
| Конфигурация | `.env` по `.env.example`: `API_TOKENS=dev-token:demo,other-token:other`, `MAX_UPLOAD_MB=5` (секреты не приводятся) |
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
2. Workflow `rollback` (Run workflow) → `rollback … success`; `curl http://localhost:8080/health` → `version` = SHA предыдущей версии.
3. Повторный push / re-run `deploy` возвращает текущую версию.

## 4. Протокол испытаний

| AT | Шаг | Ожидание | Факт | Статус | Доказательство | Дефект |
|---|---|---|---|---|---|---|
| AT-001 | 1–5 | см. выше | | ⟨PASS/FAIL/BLOCKED⟩ | ⟨лог/вывод⟩ | |
| AT-002 | 1–3 | | | | | |
| AT-003 | 1–3 | | | | | |
| AT-004 | 1 | | | | | |
| AT-005 | 1–2 | | | | | |
| AT-006 | 1–5 | | | | | |
| AT-007 | 1–2 | | | | | |
| AT-008 | 1–4 | | | | | |
| AT-009 | 1–3 | | | | | |

**Пробный прогон основного сценария (cp3):** AT-001 и AT-002 автоматически выполняются тестами `tests/e2e/test_api.py::test_at001_upload_and_report` и `::test_at002_reupload_and_diff` в каждом CI-прогоне; ручной прогон на стенде — ⟨дата, результат⟩.

## 5. Заключение

| | |
|---|---|
| Пройдено | ⟨N из 9⟩: ⟨список⟩ |
| Не пройдено / заблокировано | ⟨…⟩ |
| Исключения (WAIVED) | ⟨нет⟩ |
| Оставшиеся риски | Однократный экземпляр `app` (ADR-003); стенд доступен при включённом ноутбуке (ADR-004) |
| Решение | ⟨Релиз-кандидат готов / не готов⟩ |
