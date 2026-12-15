"""Доступ к данным. Здесь только SQL/ORM — без бизнес-правил и проверки прав."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from metacheck.domain.models import Issue, Severity
from metacheck.domain.statuses import RunStatus
from metacheck.infra.orm import DatasetRecord, IssueRecord, RunRecord, VersionRecord


class Repository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- datasets ---
    def add_dataset(self, owner: str, name: str) -> DatasetRecord:
        record = DatasetRecord(owner=owner, name=name)
        self.session.add(record)
        self.session.flush()
        return record

    def get_dataset(self, dataset_id: str) -> DatasetRecord | None:
        return self.session.get(DatasetRecord, dataset_id)

    # --- versions ---
    def next_version_number(self, dataset_id: str) -> int:
        current = self.session.scalar(
            select(func.max(VersionRecord.number)).where(VersionRecord.dataset_id == dataset_id)
        )
        return (current or 0) + 1

    def add_version(
        self, dataset_id: str, number: int, filename: str, content: bytes
    ) -> VersionRecord:
        record = VersionRecord(
            dataset_id=dataset_id, number=number, filename=filename, content=content
        )
        self.session.add(record)
        self.session.flush()
        return record

    def get_version(self, version_id: str) -> VersionRecord | None:
        return self.session.get(VersionRecord, version_id)

    def get_previous_version(self, version: VersionRecord) -> VersionRecord | None:
        return self.session.scalar(
            select(VersionRecord).where(
                VersionRecord.dataset_id == version.dataset_id,
                VersionRecord.number == version.number - 1,
            )
        )

    # --- runs ---
    def add_run(self, version_id: str) -> RunRecord:
        record = RunRecord(version_id=version_id, status=RunStatus.PENDING.value)
        self.session.add(record)
        self.session.flush()
        return record

    def get_run(self, run_id: str) -> RunRecord | None:
        return self.session.get(RunRecord, run_id)

    def replace_issues(self, run: RunRecord, issues: Iterable[Issue]) -> None:
        """Пакетная вставка: десятки тысяч строк одним executemany (NFR-002)."""
        self.session.execute(delete(IssueRecord).where(IssueRecord.run_id == run.id))
        rows = [
            {
                "run_id": run.id,
                "rule": i.rule,
                "severity": i.severity.value,
                "sku": i.sku,
                "row_number": i.row_number,
                "field": i.field,
                "message": i.message,
            }
            for i in issues
        ]
        if rows:
            self.session.connection().execute(insert(IssueRecord), rows)

    def issues_of(self, run: RunRecord) -> list[Issue]:
        return [
            Issue(r.rule, Severity(r.severity), r.sku, r.row_number, r.field, r.message)
            for r in run.issues
        ]

    def fail_unfinished_runs(self, message: str) -> int:
        result = self.session.execute(
            update(RunRecord)
            .where(RunRecord.status.in_([RunStatus.PENDING.value, RunStatus.RUNNING.value]))
            .values(status=RunStatus.FAILED.value, error_code="interrupted", error_message=message)
        )
        return int(getattr(result, "rowcount", 0) or 0)
