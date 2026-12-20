# Матрица трассируемости

Владелец: Швайковский С. А. · Статус: актуален на cp4

Статусы: **PASS** — доказательство получено (тест в CI / протокол ПСИ); **PLAN** — проверка запланирована, доказательства ещё нет; **WAIVED** — исключено по согласованию.
CI run 49546393591 = https://github.com/SiriusIsMe/metacheck/actions/runs/49546393591 (SHA `3368b0b83bd6`, артефакт `test-reports`).

| Требование | Компонент / контракт | Тест / доказательство | Статус |
|---|---|---|---|
| US-001 / AC-001 | API `POST /datasets`, `POST /datasets/{id}/versions`; CheckService.upload_version, execute_run; domain.rules | `test_at001_upload_and_report`, `test_full_check_cycle`; AT-001 (smoke на стенде); CI run 49546393591 | PASS |
| US-001 / AC-002 | domain.parsing; контракт ошибок 422 | `test_at003_invalid_file`, `test_parse_errors[*]`, `test_upload_validation`; AT-003 | PASS (CI) |
| US-001 / AC-003 | upload_version (лимит размера) | `test_at003_file_too_large`, `test_upload_validation`; AT-003 | PASS (CI) |
| US-001 / AC-004 | CheckService._owned_dataset | `test_foreign_objects_are_not_found` | PASS (CI) |
| US-002 / AC-001 | `GET /runs/{id}`, `GET /runs/{id}/report` | `test_at001_upload_and_report`; AT-001 | PASS (CI) |
| US-002 / AC-002 | report `format=csv` | `test_at001_upload_and_report`; AT-001 | PASS (CI) |
| US-002 / AC-003 | get_report → 409 | `test_report_and_diff_conflicts` | PASS (CI) |
| US-002 / AC-004 | _owned_run → 404 | `test_at004_access_isolation`; AT-004 | PASS (CI) |
| US-003 / AC-001 | `GET /versions/{id}/diff`; domain.diff.compare_issues | `test_at002_reupload_and_diff`, `test_compare_issues_on_demo_versions`; AT-002 | PASS (CI) |
| US-003 / AC-002, AC-003 | get_diff → 409 | `test_report_and_diff_conflicts`, `test_at006_missing_resources_and_validation` | PASS (CI) |
| US-004 / AC-001…003 | domain.diff.forbidden_changes (R08) | `test_r08_detects_protected_change_added_and_removed_rows`, `test_r08_allows_editable_columns`, `test_r08_detects_column_set_change`, `test_second_version_diff_and_forbidden_change`; AT-002 | PASS (CI) |
| R01–R07, R09 | domain.rules | `tests/unit/test_rules.py` (граничные значения) | PASS (CI) |
| NFR-001 | D-02 / API; D-03 лимиты | PERF-01: `results/loadtest-20261215-181212.json` — p95 15,1 мс, ошибок 0 % | PASS |
| NFR-002 | D-02 / CheckService, пакетная вставка (ADR-003) | PERF-02 (тот же прогон) — 2,10 с | PASS |
| NFR-003 | D-02 граница доверия / auth + CheckService | `test_at004_access_isolation`, `test_foreign_objects_are_not_found`, `test_at005_auth_required[*]`; AT-004, AT-005 | PASS (CI) · ПСИ |
| NFR-004 | D-02 / infra.db, recover_interrupted; SEQ-02 | `test_ready_reports_db_unavailable`, `test_recover_interrupted_runs`, `test_failure_is_recorded_as_failed`, `test_unexpected_error_hides_details`; AT-006 | PASS (CI) · ПСИ |
| NFR-005 | D-02 / api.observability | `test_json_formatter_*`, `test_metrics_render`, `test_ops_endpoints`, `test_at003_invalid_file`; AT-006 | PASS (CI) · ПСИ |
| NFR-006 | upload_version, parse_catalog; D-03 limits | `test_at003_file_too_large`, `test_parse_row_limit`; `docker stats` под 20 rps: app 15 % CPU / 120 МБ | PASS |
| NFR-007 | D-03 / том pgdata, `scripts/backup.py` | AT-008 — restore 0,5 с, integrity OK | PASS |
| NFR-008 | D-03, D-04 / Dockerfile, compose, multi-arch | job `publish` (amd64+arm64); macOS arm64 — автор; Windows 11 x86_64 — AT-007 (другой человек) | PASS |
| NFR-009 | D-04 / job lint, test | CI run 49546393591 (ruff, mypy, coverage 99 % / domain 100 %) | PASS (CI) |
| NFR-010 | D-04 / job security, image | CI run 49546393591 (gitleaks, bandit, pip-audit, trivy после триажа) | PASS (CI) |
| CD | D-04 / deploy job, `scripts/deploy.py` | AT-009 шаг 1; run 49546393591, артефакт `deploy-journal` | PASS |
| Откат | D-04 / workflow rollback, `deploy.py --rollback` | AT-009 шаги 2–3: 39a8cd515af2 → 3368b0b83bd6 → 39a8cd515af2, journal.jsonl | PASS |
Обратная проверка: каждый тест в `tests/e2e` и `tests/integration` указан хотя бы в одной строке; тесты `tests/unit` покрывают правила R01–R09 и вспомогательные модули (NFR-005, NFR-009).
