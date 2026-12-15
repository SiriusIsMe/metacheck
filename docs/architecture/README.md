# Архитектура MetaCheck

Владелец: Швайковский С. А. · Версия: соответствует тегу `cp4` / `v1.0.0` · Дата: 2026-12-11
Схемы в нотации C4 (упрощённо), исходники — Mermaid в этом файле; экспорт SVG — в `docs/architecture/svg/` (см. [Экспорт схем](#экспорт-схем)).
Сверено с `compose.yaml`, `src/metacheck/**` и `.github/workflows/ci.yml`.

**Легенда для всех схем:** прямоугольник — собственный компонент; цилиндр — хранилище; скруглённый — внешний актор/система; пунктирная рамка — граница доверия; `NFR-xxx` у элемента — где обеспечивается требование.

## D-01. Контекст

```mermaid
flowchart LR
  user(["SEO-специалист / контент-менеджер<br/>(curl, Swagger UI, Postman, smoke/CLI)"])
  checker(["Проверяющий / оператор стенда"])
  subgraph boundary["Граница проекта MetaCheck"]
    svc["MetaCheck<br/>REST API + проверка CSV<br/>NFR-003, NFR-005"]
  end
  gh(["GitHub: репозиторий, Actions, GHCR<br/>(внешняя SaaS-зависимость)"])
  user -- "HTTPS/HTTP JSON, multipart CSV<br/>Bearer-токен" --> svc
  checker -- "/health, /ready, /metrics, логи" --> svc
  gh -- "образ по SHA (CD), self-hosted runner" --> svc
```

Внешних бизнес-API нет. GitHub используется только для CI/CD и registry; локальный запуск от него не зависит (`docker compose up --build`).

## D-02. Контейнеры и компоненты

```mermaid
flowchart TB
  client(["Клиент API"])
  subgraph trust["Граница доверия: стенд (Docker, сеть compose)"]
    subgraph app["Контейнер app · FastAPI/uvicorn · 1 vCPU/512 МБ · NFR-006"]
      api["api/ — маршруты, авторизация по токену,<br/>контракт ошибок, request_id, /metrics<br/>NFR-003 · NFR-004 · NFR-005"]
      svc["app/services.py — CheckService<br/>сценарии, права владельца, статусы<br/>pending→running→done|failed · NFR-004"]
      dom["domain/ — разбор CSV, правила R01–R09,<br/>сравнение версий (чистые функции) · NFR-009"]
      bg["Фоновая задача (BackgroundTasks)<br/>execute_run · NFR-002"]
      repo["infra/ — Repository, SQLAlchemy<br/>connect_timeout 5 с · пакетная вставка · NFR-002, NFR-004"]
    end
    db[("Контейнер db · PostgreSQL 16<br/>том pgdata · NFR-007")]
    mig["Контейнер migrate · alembic upgrade head<br/>(однократно перед app)"]
  end
  client -- "HTTP/JSON · Bearer · лимит 5 МБ · NFR-001, NFR-006" --> api
  api --> svc
  svc --> dom
  api -. "add_task(run_id)" .-> bg
  bg --> svc
  svc --> repo
  repo -- "SQL (psycopg 3)" --> db
  mig -- "DDL" --> db
```

Правило зависимостей: `api → app → domain`, `app → infra`; `domain` ни от чего не зависит (ADR-001).

## D-03. Развёртывание (тестовый стенд)

```mermaid
flowchart LR
  subgraph host["Mac M1 (или Windows/Linux) · Docker Desktop · self-hosted runner GitHub Actions"]
    runner["actions-runner<br/>scripts/deploy.py"]
    subgraph proj["compose project: metacheck-test"]
      app2["app :8000 → host :8080<br/>image ghcr.io/&lt;owner&gt;/metacheck:&lt;sha&gt;<br/>healthcheck /health · NFR-006"]
      mig2["migrate (run --rm)"]
      db2[("db · postgres:16-alpine<br/>volume metacheck-test_pgdata · NFR-007")]
    end
    state["~/.metacheck-deploy/<br/>state.json · journal.jsonl"]
    backups["./backups/*.dump"]
  end
  ghcr(["GHCR"])
  ghcr -- "docker compose pull" --> app2
  runner --> proj
  runner --> state
  app2 --> db2
  mig2 --> db2
  db2 -. "scripts/backup.py (pg_dump/pg_restore)" .-> backups
```

| Параметр | Значение |
|---|---|
| Порты | `app` 8000 в контейнере; 8000 на хосте (локально) / 8080 (стенд CD); `db` — только `127.0.0.1:5432` (локально) / `127.0.0.1:5433` (стенд) |
| Секреты (без значений) | `POSTGRES_PASSWORD`, `API_TOKENS`, `SMOKE_TOKEN` — GitHub Secrets окружения `test`; локально — `.env` (не в Git) |
| Health / readiness | `/health` (процесс жив, Docker HEALTHCHECK), `/ready` (БД доступна) |
| Ресурсы | `app` и `db` — по 1 vCPU / 512 МБ (`deploy.resources.limits`) |
| Данные | Именованный том `pgdata` на проект compose; резервные копии — `backups/` |

## D-04. CI/CD

```mermaid
flowchart LR
  pr["PR / push"] --> lint["lint: ruff format, ruff, mypy --strict,<br/>OpenAPI --check · NFR-009"]
  pr --> test["test: pytest + PostgreSQL service,<br/>coverage ≥70% / domain ≥80%, 0 skipped · NFR-009"]
  pr --> sec["security: gitleaks, bandit, pip-audit · NFR-010"]
  pr --> img["image: docker build + trivy · NFR-010"]
  lint & test & sec & img --> gate{"push в main?"}
  gate -- нет --> stop["merge разрешён при зелёных job"]
  gate -- да --> pub["publish: buildx amd64+arm64 → GHCR<br/>тег = SHA (неизменяемый) · NFR-008"]
  pub --> dep["deploy (self-hosted, env test):<br/>pull → migrate → up → smoke"]
  dep -- "smoke FAIL" --> rb["автооткат на state.previous + smoke"]
  dep -- "OK" --> ok["state.json, journal.jsonl, артефакт"]
  manual["workflow rollback (вручную)"] --> rb
```

## SEQ-01. Основной сценарий: загрузка → проверка → отчёт

```mermaid
sequenceDiagram
  autonumber
  actor U as Пользователь
  participant A as API
  participant S as CheckService
  participant D as domain
  participant DB as PostgreSQL
  U->>A: POST /datasets/{id}/versions (CSV, Bearer)
  A->>S: upload_version(owner, id, file)
  S->>D: parse_catalog(content)  (формат, столбцы, sku)
  S->>DB: INSERT version N+1, run(status=pending)
  A-->>U: 202 {run_id, status: pending}
  A->>S: background: execute_run(run_id)
  S->>DB: UPDATE run: running
  S->>D: check_rows() + forbidden_changes(prev, cur)
  S->>DB: INSERT issues (пакетно), run: done, summary
  U->>A: GET /runs/{run_id}
  A-->>U: 200 {status: done, summary}
  U->>A: GET /runs/{run_id}/report?format=csv
  A-->>U: 200 text/csv
```

## SEQ-02. Отказы: битый файл и сбой проверки

```mermaid
sequenceDiagram
  autonumber
  actor U as Пользователь
  participant A as API
  participant S as CheckService
  participant DB as PostgreSQL
  U->>A: POST .../versions (не UTF-8 / нет столбцов)
  A->>S: upload_version
  S-->>A: InvalidFile(code)
  A-->>U: 422 {error: {code, message, request_id}} — версия не создана
  Note over S,DB: Сбой во время фоновой проверки
  S->>DB: run: running
  S--xS: исключение при обработке
  S->>DB: run: failed, error_code=internal_error
  U->>A: GET /runs/{id}
  A-->>U: 200 {status: failed, error_code}
  Note over S,DB: Рестарт app во время проверки
  S->>DB: при старте: pending/running → failed (interrupted)
```

## ERD. Схема хранения

```mermaid
erDiagram
  datasets ||--o{ dataset_versions : "имеет версии"
  dataset_versions ||--|| check_runs : "проверяется"
  check_runs ||--o{ issues : "находит"
  datasets {
    varchar36 id PK
    varchar100 owner "индекс; владелец токена"
    varchar200 name
    timestamptz created_at
  }
  dataset_versions {
    varchar36 id PK
    varchar36 dataset_id FK "ON DELETE CASCADE"
    int number "UNIQUE(dataset_id, number)"
    varchar255 filename
    bytea content "исходный CSV"
    timestamptz created_at
  }
  check_runs {
    varchar36 id PK
    varchar36 version_id FK "UNIQUE"
    varchar20 status "pending|running|done|failed; индекс"
    varchar50 error_code
    text error_message
    json summary
    timestamptz created_at
    timestamptz started_at
    timestamptz finished_at
  }
  issues {
    int id PK
    varchar36 run_id FK "индекс"
    varchar10 rule
    varchar10 severity
    varchar100 sku
    int row_number
    varchar100 field
    text message
  }
```

Миграции: `migrations/versions/0001_initial_schema.py` (upgrade/downgrade проверяются в тестах — схема тестовой БД создаётся `alembic downgrade base && upgrade head`).

## Экспорт схем

Готовые SVG лежат в [`svg/`](svg/): `D-01-context.svg`, `D-02-containers.svg`, `D-03-deployment.svg`, `D-04-cicd.svg`, `SEQ-01-main.svg`, `SEQ-02-failures.svg`, `ERD.svg`, `USM.svg`. После правки исходника экспорт повторяется (нужен Node.js):

```bash
npx -y @mermaid-js/mermaid-cli -i docs/architecture/README.md -o docs/architecture/svg/arch.svg
npx -y @mermaid-js/mermaid-cli -i docs/requirements/usm.md -o docs/architecture/svg/usm.svg
```

mermaid-cli создаёт файлы `arch-1.svg` … `arch-7.svg` в порядке схем в документе (D-01, D-02, D-03, D-04, SEQ-01, SEQ-02, ERD) — переименуйте их, как выше. Без Node.js: вставить блок в https://mermaid.live и скачать SVG.
