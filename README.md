# MetaCheck — проверка SEO-мета-тегов каталога

Сервис принимает CSV-выгрузку мета-тегов интернет-магазина (Meta Title / Description / Keywords на RU и EN), проверяет её по правилам и показывает ошибки по строкам. После исправления сравнивает новую версию с предыдущей: что исправлено, что осталось, что сломалось заново и не задеты ли столбцы, которые менять нельзя.

Курсовой сервисный проект НИС «Промышленное программирование», НИУ ВШЭ, 2026.

## Команда

| ФИО | Группа | Зона ответственности | Артефакты |
|---|---|---|---|
| Швайковский Сергей Алексеевич | КНАД242 | Весь проект (одиночный): требования, архитектура, backend, тесты, CI/CD, эксплуатация, защита | Все документы `docs/`, код `src/`, тесты `tests/`, `scripts/`, CI/CD `.github/` |

## Быстрый старт

1. **Запустите Docker Desktop** и дождитесь статуса *Engine running* (иконка кита в трее / строке меню). Без запущенного Docker команды ниже завершатся ошибкой.

2. В терминале, в папке проекта:
```bash
git clone https://github.com/SiriusIsMe/metacheck.git && cd metacheck
cp .env.example .env            # Windows PowerShell: Copy-Item .env.example .env
docker compose up --build       # БД → миграции → сервис на http://localhost:8000
```

3. Дождитесь в логе строки `service started`. Окно не закрывайте.

4. Во **втором** терминале, в той же папке, проверьте работу:
```bash
python3 scripts/smoke.py --url http://localhost:8000 --token dev-token   # Windows: python
```

Ожидается `SMOKE PASS`.

```bash
git clone https://github.com/SiriusIsMe/metacheck.git && cd metacheck
cp .env.example .env            # Windows PowerShell: Copy-Item .env.example .env
docker compose up --build       # БД → миграции → сервис на http://localhost:8000
```
Проверка (во втором терминале):

```bash
python3 scripts/smoke.py --url http://localhost:8000 --token dev-token   # Windows: python
```

- Swagger UI: http://localhost:8000/docs · health: `/health` · readiness: `/ready` · метрики: `/metrics`
- Демо-файлы: `tests/data/catalog_v1.csv`, `tests/data/catalog_v2.csv`; примеры вызовов — [docs/api/README.md](docs/api/README.md), [api/requests.http](api/requests.http)
- Остановка: `Ctrl+C`, затем `docker compose down` (данные сохраняются в томе) или `docker compose down -v` (удалить данные)

Требования к ресурсам: ~1 ГБ RAM для контейнеров, порт 8000 свободен. Тестовые учётные данные: токены `dev-token` (пользователь demo) и `other-token` (пользователь other) из `.env.example`.

## Разработка и тесты

```bash
# python версии 3.12+
python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
docker compose up -d db                                # PostgreSQL на 127.0.0.1:5432
# создать тестовую БД один раз:
docker compose exec db psql -U metacheck -c "CREATE DATABASE metacheck_test"
export TEST_DATABASE_URL=postgresql+psycopg://metacheck:metacheck@localhost:5432/metacheck_test
#   PowerShell: $env:TEST_DATABASE_URL="postgresql+psycopg://metacheck:metacheck@localhost:5432/metacheck_test"

ruff format --check . && ruff check . && mypy          # формат, линтер, типы
pytest --cov                                           # все тесты + покрытие
python scripts/export_openapi.py                       # обновить api/openapi.json после изменения API
```

Если порт 5432 занят локальным PostgreSQL, задайте в `.env` `DB_BIND=127.0.0.1:5434` и поменяйте порт в `TEST_DATABASE_URL`. Без `TEST_DATABASE_URL` выполняются только unit-тесты (тесты с БД помечаются skipped).

Процесс: ветка → PR с self-review по [шаблону](.github/pull_request_template.md) → зелёный CI → merge в `main` → автоматический деплой на тестовый стенд.

## Структура

```
src/metacheck/
  domain/   правила R01–R09, разбор CSV, сравнение версий, статусы — чистые функции
  app/      сценарии (CheckService), права владельца, ошибки прикладного слоя
  infra/    SQLAlchemy-модели, Repository, подключение к БД
  api/      FastAPI: маршруты, контракт ошибок, логи/метрики
migrations/ Alembic          tests/ unit · integration · e2e          scripts/ smoke, deploy, backup, loadtest
api/        openapi.json, requests.http                               .github/ CI/CD, шаблон PR
```

## Документация

| Раздел | Документ |
|---|---|
| Продукт | [Паспорт, бизнес-требования, риски](docs/product/brief.md) |
| Требования | [USM](docs/requirements/usm.md) · [User Stories](docs/requirements/stories.md) · [НФТ](docs/requirements/nfr.md) · [Трассируемость](docs/requirements/traceability.md) · [Backlog](docs/requirements/backlog.md) |
| Архитектура | [Схемы D-01…D-04, последовательности, ERD](docs/architecture/README.md) · ADR: [001](docs/adr/ADR-001-modular-monolith.md) · [002](docs/adr/ADR-002-storage.md) · [003](docs/adr/ADR-003-background-processing.md) · [004](docs/adr/ADR-004-deployment.md) |
| Контракт | [OpenAPI](api/openapi.json) · [описание API и ошибок](docs/api/README.md) |
| Качество | [Стратегия тестирования](docs/quality/test-strategy.md) · [Отчёт качества и НФТ](docs/quality/report.md) |
| Приёмка | [ПСИ и протокол](docs/acceptance/psi.md) |
| Эксплуатация | [Runbook](docs/operations/runbook.md) |
| Защита | [Pitch и сценарий демо](docs/defense/) |
| История | [CHANGELOG](CHANGELOG.md) |

## Контрольные точки

| Точка | Тег | Commit SHA | Что сдано | Демо / CI / проверки | Статус |
|---|---|---|---|---|---|
| КТ-1 | `cp1` | `b6b4593cf4ae` | brief, USM, stories, NFR, backlog, README | [тег cp1](https://github.com/SiriusIsMe/metacheck/tree/cp1) | Готово |
| КТ-2 | `cp2` | `3368b0b83bd6` | Архитектура, ADR, OpenAPI, каркас, Docker, CI | [CI/CD run](https://github.com/SiriusIsMe/metacheck/actions/runs/49546393591) | Готово |
| КТ-3 | `cp3` | `3368b0b83bd6` | MVP (US-001…004), тесты, отчёт качества, CD, черновик ПСИ | [CI/CD + deploy](https://github.com/SiriusIsMe/metacheck/actions/runs/49546393591) | Готово |
| КТ-4 | `cp4` | `2b4e11957c6c` | Релиз-кандидат: ПСИ с протоколом, отчёт НФТ, runbook, откат, backup/restore, независимый запуск на Windows | [rollback](https://github.com/SiriusIsMe/metacheck/actions/runs/49565477687) · [результаты НФТ](docs/quality/report.md) · [AT-007](docs/acceptance/evidence/at-007-windows.jpg) | Готово |

Изменения между точками — в [CHANGELOG](CHANGELOG.md).

## Матрица вклада

| Артефакт / PR | Ответственный | Проверка | Вклад |
|---|---|---|---|
| Требования (`docs/product`, `docs/requirements`) | Швайковский С. А. | Self-review, защита КТ-1 | 100 % |
| Архитектура, ADR, OpenAPI | Швайковский С. А. | `export_openapi.py --check` в CI, защита КТ-2 | 100 % |
| `domain/` (правила, разбор, сравнение) | Швайковский С. А. | unit-тесты, покрытие 100 % | 100 % |
| `app/`, `infra/`, `api/` | Швайковский С. А. | integration + e2e тесты | 100 % |
| CI/CD, скрипты эксплуатации | Швайковский С. А. | зелёный pipeline, AT-008, AT-009 | 100 % |
| ПСИ, runbook, отчёт качества | Швайковский С. А. | протокол ПСИ | 100 % |
| Независимый запуск (AT-007, Windows 11) | Внешний исполнитель по README | Скриншот `SMOKE PASS`, протокол ПСИ | проверка, без изменений кода |


**Использование AI.** При разработке использовался ассистент Claude (генерация черновиков кода, тестов и документов). Весь сгенерированный материал прочитан, проверен запуском тестов и при необходимости переработан автором.

## Известные ограничения

Один экземпляр сервиса (фоновая проверка в процессе, ADR-003); проверка, прерванная рестартом, помечается `failed` и требует повторной загрузки; пороги правил — значения по умолчанию (настройка — в следующем релизе). Подробнее — [CHANGELOG](CHANGELOG.md#известные-ограничения).
