# Backlog MVP

Владелец всех задач: Швайковский С. А. Рабочая копия — GitHub Issues + Project (колонки Todo / In progress / Done); этот файл — снимок для сдачи и импорта.
Оценка — в часах работы автора (с учётом разбора кода, сгенерированного с помощью AI).

| # | Задача | Связь | Приоритет | Оценка, ч | Этап | Статус |
|---|---|---|---|---|---|---|
| T-01 | Паспорт, BR, риски, USM, stories, NFR | BR-001…003, US-001…004 | Must | 3 | cp1 | Done |
| T-02 | Репозиторий, защита main, шаблон PR, Project | NFR-009 | Must | 1 | cp1 | Done |
| T-03 | Архитектурные схемы D-01…D-04, SEQ-01/02, ERD, ADR-001…004 | все NFR | Must | 3 | cp2 | Done |
| T-04 | Каркас: FastAPI, SQLAlchemy, Alembic, первая миграция | US-001 | Must | 2 | cp2 | Done |
| T-05 | Dockerfile, compose, `.env.example` | NFR-008 | Must | 1 | cp2 | Done |
| T-06 | CI: ruff, mypy, pytest, сборка образа, gitleaks | NFR-009, NFR-010 | Must | 1.5 | cp2 | Done |
| T-07 | Разбор CSV, ошибки формата | US-001, NFR-006 | Must | 1 | cp3 | Done |
| T-08 | Правила R01–R07, R09 + unit-тесты | US-001, US-002 | Must | 2 | cp3 | Done |
| T-09 | Статусы проверки, фоновая обработка, восстановление после рестарта | US-001, NFR-004 | Must | 1.5 | cp3 | Done |
| T-10 | Отчёт JSON/CSV | US-002 | Must | 1 | cp3 | Done |
| T-11 | Версии, сравнение, R08 | US-003, US-004 | Must | 2 | cp3 | Done |
| T-12 | Токены и изоляция владельцев | NFR-003 | Must | 1 | cp3 | Done |
| T-13 | Интеграционные и e2e-тесты, coverage gates | NFR-009 | Must | 2 | cp3 | Done |
| T-14 | CD: GHCR multi-arch, self-hosted runner, deploy + smoke + автооткат | NFR-008 | Must | 3 | cp3 | Done |
| T-15 | SAST, pip-audit, trivy, проверка OpenAPI в CI | NFR-010 | Must | 1 | cp3 | Done |
| T-16 | JSON-логи, request_id, /metrics | NFR-005 | Must | 1 | cp4 | Done |
| T-17 | Нагрузочный тест PERF-01/02 и отчёт | NFR-001, NFR-002 | Must | 1.5 | cp4 | Prog (прогон на стенде) |
| T-18 | Backup/restore + пробное восстановление | NFR-007 | Must | 1 | cp4 | Prog (прогон на стенде) |
| T-19 | Runbook, ПСИ с протоколом, CHANGELOG | все | Must | 2 | cp4 | Prog (протокол на стенде) |
| T-20 | Pitch deck, сценарий демо, резервная запись | — | Must | 3 | защита | Todo |
| T-21 | US-005 настраиваемые пороги | US-005 | Should | 3 | после v1.0 | Todo |
| T-22 | US-006 уведомления в Telegram | US-006 | Could | 3 | после v1.0 | Todo |
