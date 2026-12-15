# REST API MetaCheck v1

Владелец: Швайковский С. А. · Контракт (машиночитаемый): [`api/openapi.json`](../../api/openapi.json) — генерируется из кода (`python scripts/export_openapi.py`), CI проверяет актуальность. Интерактивно: `http://localhost:8000/docs` (Swagger UI).
Примеры вызовов: [`api/requests.http`](../../api/requests.http) (VS Code REST Client / JetBrains HTTP Client) и curl ниже.

## Общие правила

| Тема | Правило |
|---|---|
| Версия | Префикс `/api/v1`; несовместимые изменения — только в `/api/v2` |
| Доступ | `Authorization: Bearer <токен>`; токены и владельцы — переменная `API_TOKENS` (`токен:владелец,…`) |
| Изоляция | Чужие объекты возвращают `404`, как несуществующие (NFR-003) |
| Лимиты | Файл ≤ 5 МБ (`MAX_UPLOAD_MB`), ≤ 50 000 строк |
| Трассировка | Заголовок `X-Request-ID` (можно передать свой); он же в теле ошибки |
| Идемпотентность | `GET` идемпотентны. Повторный `POST .../versions` создаёт новую версию — клиент не должен повторять его автоматически |

## Контракт ошибок

```json
{"error": {"code": "missing_columns", "message": "Нет обязательных столбцов: sku", "request_id": "9f1c…"}}
```

| HTTP | code | Когда |
|---|---|---|
| 401 | `unauthorized` | Нет или неверный токен |
| 404 | `not_found` | Объект не существует или принадлежит другому владельцу; неизвестный путь |
| 409 | `run_not_finished` | Отчёт / сравнение запрошены до завершения проверки |
| 409 | `no_previous_version` | Сравнение для первой версии |
| 413 | `payload_too_large` | Файл больше лимита |
| 422 | `bad_encoding`, `empty_file`, `missing_columns`, `no_rows`, `empty_sku`, `duplicate_sku`, `too_many_rows` | Файл нельзя разобрать |
| 422 | `validation_error` | Неверное тело / параметры запроса |
| 500 | `internal_error` | Непредвиденная ошибка (детали только в логе) |
| 503 | `db_unavailable` | `/ready`: БД недоступна |

## Эндпоинты

| Метод и путь | Назначение | Успех | История |
|---|---|---|---|
| `POST /api/v1/datasets` `{"name": "..."}` | Создать набор (каталог) | 201 | US-001 |
| `GET /api/v1/datasets/{dataset_id}` | Набор и список версий со статусами | 200 | US-003 |
| `POST /api/v1/datasets/{dataset_id}/versions` (multipart `file`) | Загрузить CSV, создать версию N+1 и проверку | 202 | US-001, US-003 |
| `GET /api/v1/runs/{run_id}` | Статус `pending/running/done/failed` и сводка | 200 | US-002 |
| `GET /api/v1/runs/{run_id}/report?format=json\|csv` | Отчёт с проблемами по строкам | 200 | US-002 |
| `GET /api/v1/versions/{version_id}/diff` | Исправлено / осталось / новое относительно N−1 | 200 | US-003, US-004 |
| `GET /health`, `GET /ready`, `GET /metrics` | Эксплуатация | 200 / 503 | NFR-004, NFR-005 |

## Пример (curl, macOS/Linux; в PowerShell используйте `curl.exe`)

```bash
T="Authorization: Bearer dev-token"; U=http://localhost:8000/api/v1
DS=$(curl -s -H "$T" -H "Content-Type: application/json" -d '{"name":"Каталог"}' $U/datasets | python3 -c "import sys,json;print(json.load(sys.stdin)['id'])")
RUN=$(curl -s -H "$T" -F file=@tests/data/catalog_v1.csv $U/datasets/$DS/versions | python3 -c "import sys,json;print(json.load(sys.stdin)['run_id'])")
curl -s -H "$T" $U/runs/$RUN
curl -s -H "$T" "$U/runs/$RUN/report?format=csv"
V2=$(curl -s -H "$T" -F file=@tests/data/catalog_v2.csv $U/datasets/$DS/versions | python3 -c "import sys,json;print(json.load(sys.stdin)['id'])")
curl -s -H "$T" $U/versions/$V2/diff
```
