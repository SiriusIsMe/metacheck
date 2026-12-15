# Runbook: тестовый стенд MetaCheck

Владелец: Швайковский С. А. · Статус: актуален на cp4

## 1. Назначение и состав

| | |
|---|---|
| Назначение | Учебный тестовый стенд для приёмки (CD-цель) |
| Хост | MacBook M1 автора, Docker Desktop, self-hosted runner GitHub Actions (метка `self-hosted`) |
| Compose-проект | `metacheck-test` (локальная разработка — `metacheck`) |
| Сервисы | `app` (порт хоста **8080**), `db` (PostgreSQL 16, том `metacheck-test_pgdata`), `migrate` (однократный) |
| Версия | `curl -s localhost:8080/health` → поле `version` = commit SHA; история — `~/.metacheck-deploy/journal.jsonl` |
| Секреты (значения не хранятся в репозитории) | GitHub → Settings → Environments → `test`: `TEST_POSTGRES_PASSWORD`, `TEST_API_TOKENS` (`токен:владелец,…`), `TEST_SMOKE_TOKEN` (один из токенов) |
| Ограничение | Только **один** экземпляр `app` (ADR-003) |

Для ручных команд ниже задайте те же переменные, что в CD:

```bash
# macOS / Linux
export DEPLOY_PROJECT=metacheck-test APP_PORT=8080 POSTGRES_PASSWORD=... API_TOKENS=... SMOKE_TOKEN=...
```
```powershell
# Windows PowerShell
$env:DEPLOY_PROJECT="metacheck-test"; $env:APP_PORT="8080"; $env:POSTGRES_PASSWORD="..."; $env:API_TOKENS="..."; $env:SMOKE_TOKEN="..."
```
(На Windows вместо `python3` — `python`.)

## 2. Первичная настройка стенда (один раз)

1. Установить Docker Desktop, Python 3.10+ (на macOS есть `python3`), Git.
2. GitHub → репозиторий → Settings → Actions → Runners → **New self-hosted runner** → выполнить показанные команды (macOS ARM64 / Windows x64). Запуск: `./run.sh` (или `./svc.sh install && ./svc.sh start` для автозапуска; на Windows — `run.cmd` / служба).
3. Settings → Environments → создать `test`, добавить три секрета из раздела 1.
4. Settings → Actions → General → **Fork pull request workflows** — не запускать для внешних форков (runner имеет доступ к Docker).
5. Пакет образа в GHCR после первого publish: оставить приватным (runner логинится `GITHUB_TOKEN`) или сделать публичным.

## 3. Запуск / остановка

| Действие | Команда |
|---|---|
| Деплой версии | `python3 scripts/deploy.py --image ghcr.io/<owner>/metacheck:<sha12>` (обычно делает CD) |
| Статус | `docker compose -p metacheck-test ps` |
| Остановка без потери данных | `docker compose -p metacheck-test stop` |
| Запуск после остановки | `docker compose -p metacheck-test start` |
| Полное удаление **с данными** | `docker compose -p metacheck-test down -v` (сначала сделайте backup) |

## 4. Проверка результата (smoke)

```bash
python3 scripts/smoke.py --url http://localhost:8080 --token "$SMOKE_TOKEN"   # ожидается SMOKE PASS
curl -s localhost:8080/ready        # {"status":"ready"}
curl -s localhost:8080/metrics      # счётчики
```

## 5. Откат

- **Автоматически:** если smoke после деплоя не прошёл, `deploy.py` возвращает предыдущий образ и повторяет smoke; job `deploy` помечается failed, в журнале `auto-rollback`.
- **Вручную:** GitHub → Actions → **rollback** → Run workflow, или на стенде `python3 scripts/deploy.py --rollback`. Повторный откат переключает обратно (state хранит две последние версии).
- **БД:** откат приложения схему не откатывает — миграции совместимы вперёд (ADR-004). Если релиз содержал несовместимую миграцию: перед деплоем был сделан backup → откат образа + `python3 scripts/backup.py restore <файл>`; данные после копии теряются (указывается в CHANGELOG).
- Проверка после отката: `curl -s localhost:8080/health` — `version` равен SHA предыдущей версии; smoke PASS.

## 6. Резервное копирование и восстановление

```bash
python3 scripts/backup.py backup                    # перед каждым ручным релизом и перед down -v
python3 scripts/backup.py counts                    # строки по таблицам
python3 scripts/backup.py restore backups/metacheck-YYYYmmdd-HHMMSS.dump
```
`restore` выполняет `pg_restore --clean` и сравнивает число строк с файлом `.counts.json`, сохранённым при backup (`integrity OK`). Целевое время — ≤ 5 мин (NFR-007). Файлы копий в Git не попадают (`.gitignore`); храните их вне репозитория.

## 7. Логи и метрики

- Логи: `docker compose -p metacheck-test logs -f app` — по одной JSON-строке: `ts, level, logger, msg, request_id, method, route, status, duration_ms`; проверки — `msg: "check finished"` с `run_id`, `status`, `duration_s`.
- Найти запрос пользователя: взять `request_id` из ответа об ошибке (поле `error.request_id` или заголовок `X-Request-ID`) → `docker compose -p metacheck-test logs app | grep <request_id>`.
- Метрики (`/metrics`): `metacheck_http_requests_total{route,class}`, `metacheck_http_request_seconds_sum/count`, `metacheck_check_runs_total{status}`, `metacheck_check_run_seconds_sum/count`. Тревожные признаки: рост `class="5xx"`, `status="failed"`.
- Ресурсы: `docker stats` (лимиты 1 vCPU / 512 МБ на `app` и `db`).

## 8. Диагностика отказов

### О-1. Недоступна база данных
**Симптомы:** `/ready` → 503 `db_unavailable`; API → 500 `internal_error`; в логах `OperationalError`.
1. `docker compose -p metacheck-test ps db` — контейнер запущен и `healthy`?
2. `docker compose -p metacheck-test logs --tail 50 db` — нет ли ошибок диска / пароля.
3. Если остановлен: `docker compose -p metacheck-test start db`; через ≤ 15 с `/ready` = 200 (пул переподключится сам, `pool_pre_ping`).
4. Если не стартует из-за повреждения данных: `down` (без `-v`) → `up -d db` → при необходимости восстановить из backup (раздел 6).
**Безопасно:** перезапуск `db` и `app`. **Небезопасно:** `down -v` без свежего backup.

### О-2. Проверка завершилась ошибкой или «зависла»
**Симптомы:** `GET /runs/{id}` → `status: failed` (`error_code: internal_error` или `interrupted`) либо долго `pending/running`.
1. Найти в логах `check failed` / `check finished` с этим `run_id`: `docker compose -p metacheck-test logs app | grep <run_id>` — там тип исключения и стек.
2. `interrupted` — сервис перезапускался во время проверки; это ожидаемо (ADR-003): попросить пользователя загрузить файл повторно.
3. `internal_error` — сохранить файл пользователя (с его согласия) и воспроизвести локально: `pytest`-тест с этим файлом → исправление → релиз.
4. Долго `running` без рестарта — проверить `docker stats` (упор в лимит памяти/CPU) и размер файла; при OOM контейнер перезапустится, проверка станет `interrupted`.

### О-3. Деплой упал
1. Открыть лог job `deploy` и артефакт `deploy-journal`.
2. Ошибка `pull` → проверить логин в GHCR и права пакета; ошибка `migrate` → лог `docker compose -p metacheck-test logs migrate`; smoke FAIL → автооткат уже выполнен, см. логи `app`.
3. Исправить в новой ветке → PR → merge (повторный деплой).
