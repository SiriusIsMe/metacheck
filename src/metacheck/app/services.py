"""Прикладные сценарии: загрузка версии, проверка, отчёт, сравнение версий.

Здесь живут проверка прав владельца и переходы статусов; правила проверки —
в metacheck.domain, работа с БД — в metacheck.infra.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from metacheck.app.errors import Conflict, InvalidFile, NotFound, PayloadTooLarge
from metacheck.domain.diff import compare_issues, forbidden_changes
from metacheck.domain.models import CheckSummary, Issue, RuleConfig
from metacheck.domain.parsing import ParseError, parse_catalog
from metacheck.domain.rules import check_rows
from metacheck.domain.statuses import RunStatus, transition
from metacheck.infra.orm import DatasetRecord, RunRecord, VersionRecord
from metacheck.infra.repository import Repository

log = logging.getLogger("metacheck.service")


@dataclass(frozen=True)
class VersionView:
    id: str
    number: int
    filename: str
    run_id: str
    status: str
    created_at: datetime


@dataclass(frozen=True)
class DatasetView:
    id: str
    name: str
    created_at: datetime
    versions: list[VersionView]


@dataclass(frozen=True)
class RunView:
    id: str
    version_id: str
    dataset_id: str
    version_number: int
    status: str
    summary: dict[str, Any] | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    finished_at: datetime | None


@dataclass(frozen=True)
class DiffView:
    version_id: str
    previous_version_id: str
    counts: dict[str, int]
    fixed: list[Issue]
    remaining: list[Issue]
    new: list[Issue]


RunObserver = Callable[[str, float], None]  # (итоговый статус, длительность в секундах)


def _version_view(v: VersionRecord) -> VersionView:
    return VersionView(v.id, v.number, v.filename, v.run.id, v.run.status, v.created_at)


def _run_view(run: RunRecord) -> RunView:
    v = run.version
    return RunView(
        id=run.id,
        version_id=v.id,
        dataset_id=v.dataset_id,
        version_number=v.number,
        status=run.status,
        summary=run.summary,
        error_code=run.error_code,
        error_message=run.error_message,
        created_at=run.created_at,
        finished_at=run.finished_at,
    )


class CheckService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        max_upload_bytes: int,
        max_rows: int,
        rule_config: RuleConfig | None = None,
        on_run_finished: RunObserver | None = None,
    ) -> None:
        self._sessions = session_factory
        self._max_bytes = max_upload_bytes
        self._max_rows = max_rows
        self._rules = rule_config or RuleConfig()
        self._on_finished = on_run_finished

    # --- права доступа: чужие объекты неотличимы от несуществующих (NFR-003) ---
    @staticmethod
    def _owned_dataset(repo: Repository, owner: str, dataset_id: str) -> DatasetRecord:
        ds = repo.get_dataset(dataset_id)
        if ds is None or ds.owner != owner:
            raise NotFound("Набор данных не найден")
        return ds

    @staticmethod
    def _owned_run(repo: Repository, owner: str, run_id: str) -> RunRecord:
        run = repo.get_run(run_id)
        if run is None or run.version.dataset.owner != owner:
            raise NotFound("Проверка не найдена")
        return run

    # --- сценарии ---
    def create_dataset(self, owner: str, name: str) -> DatasetView:
        with self._sessions.begin() as session:
            ds = Repository(session).add_dataset(owner, name)
            return DatasetView(ds.id, ds.name, ds.created_at, [])

    def get_dataset(self, owner: str, dataset_id: str) -> DatasetView:
        with self._sessions() as session:
            ds = self._owned_dataset(Repository(session), owner, dataset_id)
            return DatasetView(
                ds.id, ds.name, ds.created_at, [_version_view(v) for v in ds.versions]
            )

    def upload_version(
        self, owner: str, dataset_id: str, filename: str, content: bytes
    ) -> VersionView:
        """US-001/US-003: принять файл, быстро проверить формат, поставить проверку в очередь."""
        if len(content) > self._max_bytes:
            raise PayloadTooLarge(f"Файл больше {self._max_bytes // (1024 * 1024)} МБ")
        try:
            parse_catalog(content, self._max_rows)
        except ParseError as exc:
            raise InvalidFile(exc.message, code=exc.code) from exc

        with self._sessions.begin() as session:
            repo = Repository(session)
            self._owned_dataset(repo, owner, dataset_id)
            number = repo.next_version_number(dataset_id)
            version = repo.add_version(dataset_id, number, filename, content)
            run = repo.add_run(version.id)
            return VersionView(version.id, number, filename, run.id, run.status, version.created_at)

    def execute_run(self, run_id: str) -> None:
        """Фоновая часть US-001: применить правила и сохранить проблемы."""
        started = time.perf_counter()
        with self._sessions.begin() as session:
            repo = Repository(session)
            run = repo.get_run(run_id)
            if run is None:
                log.warning("run not found", extra={"run_id": run_id})
                return
            run.status = transition(RunStatus(run.status), RunStatus.RUNNING)
            run.started_at = datetime.now(UTC)

        final = RunStatus.FAILED
        try:
            final = self._check(run_id)
        except Exception as exc:  # фиксируем любой сбой как failed, а не теряем задачу
            log.exception("check failed", extra={"run_id": run_id})
            self._mark_failed(run_id, "internal_error", type(exc).__name__)
        finally:
            duration = time.perf_counter() - started
            log.info(
                "check finished",
                extra={"run_id": run_id, "status": final.value, "duration_s": round(duration, 3)},
            )
            if self._on_finished:
                self._on_finished(final.value, duration)

    def _check(self, run_id: str) -> RunStatus:
        with self._sessions.begin() as session:
            repo = Repository(session)
            run = repo.get_run(run_id)
            assert run is not None  # noqa: S101 — инвариант: run создан до постановки задачи
            rows = parse_catalog(run.version.content, self._max_rows)
            issues, _ = check_rows(rows, self._rules)

            previous = repo.get_previous_version(run.version)
            if previous is not None:
                issues += forbidden_changes(parse_catalog(previous.content, self._max_rows), rows)
                issues.sort(key=lambda i: (i.row_number, i.rule, i.field))

            repo.replace_issues(run, issues)
            run.summary = CheckSummary.from_issues(len(rows), issues).as_dict()
            run.status = transition(RunStatus(run.status), RunStatus.DONE)
            run.finished_at = datetime.now(UTC)
            return RunStatus.DONE

    def _mark_failed(self, run_id: str, code: str, message: str) -> None:
        with self._sessions.begin() as session:
            run = Repository(session).get_run(run_id)
            if run is None:
                return
            run.status = transition(RunStatus(run.status), RunStatus.FAILED)
            run.error_code, run.error_message = code, message
            run.finished_at = datetime.now(UTC)

    def get_run(self, owner: str, run_id: str) -> RunView:
        with self._sessions() as session:
            return _run_view(self._owned_run(Repository(session), owner, run_id))

    def get_report(self, owner: str, run_id: str) -> tuple[RunView, list[Issue]]:
        """US-002: отчёт доступен только по завершённой проверке."""
        with self._sessions() as session:
            repo = Repository(session)
            run = self._owned_run(repo, owner, run_id)
            if run.status != RunStatus.DONE:
                raise Conflict(f"Проверка в статусе {run.status}", code="run_not_finished")
            return _run_view(run), repo.issues_of(run)

    def get_diff(self, owner: str, version_id: str) -> DiffView:
        """US-003: что исправлено, что осталось и что появилось по сравнению с прошлой версией."""
        with self._sessions() as session:
            repo = Repository(session)
            version = repo.get_version(version_id)
            if version is None or version.dataset.owner != owner:
                raise NotFound("Версия не найдена")
            previous = repo.get_previous_version(version)
            if previous is None:
                raise Conflict("Это первая версия, сравнивать не с чем", "no_previous_version")
            for v in (previous, version):
                if v.run.status != RunStatus.DONE:
                    raise Conflict(f"Проверка версии {v.number} не завершена", "run_not_finished")
            diff = compare_issues(repo.issues_of(previous.run), repo.issues_of(version.run))
            return DiffView(
                version.id, previous.id, diff.counts(), diff.fixed, diff.remaining, diff.new
            )

    def recover_interrupted(self) -> int:
        """При старте: проверки, прерванные перезапуском, помечаются failed (ADR-003)."""
        with self._sessions.begin() as session:
            return Repository(session).fail_unfinished_runs("Прервано перезапуском сервиса")
