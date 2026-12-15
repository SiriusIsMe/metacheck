"""Интеграционные тесты прикладного слоя с настоящим PostgreSQL."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session, sessionmaker

from metacheck.app.errors import Conflict, InvalidFile, NotFound, PayloadTooLarge
from metacheck.app.services import CheckService
from metacheck.infra.repository import Repository

pytestmark = pytest.mark.db


@pytest.fixture
def finished() -> list[tuple[str, float]]:
    return []


@pytest.fixture
def service(
    session_factory: sessionmaker[Session], finished: list[tuple[str, float]]
) -> CheckService:
    return CheckService(
        session_factory,
        max_upload_bytes=100_000,
        max_rows=1000,
        on_run_finished=lambda status, sec: finished.append((status, sec)),
    )


def test_full_check_cycle(
    service: CheckService, csv_v1: bytes, finished: list[tuple[str, float]]
) -> None:
    ds = service.create_dataset("alice", "Каталог")
    v = service.upload_version("alice", ds.id, "v1.csv", csv_v1)
    assert v.number == 1 and v.status == "pending"

    service.execute_run(v.run_id)

    run, issues = service.get_report("alice", v.run_id)
    assert run.status == "done"
    assert run.summary == {
        "total_rows": 5,
        "errors": 12,
        "warnings": 4,
        "by_rule": {"R01": 1, "R02": 1, "R03": 1, "R04": 8, "R05": 2, "R06": 1, "R07": 1, "R09": 1},
    }
    assert len(issues) == 16
    assert finished and finished[0][0] == "done"


def test_second_version_diff_and_forbidden_change(
    service: CheckService, csv_v1: bytes, csv_v2: bytes
) -> None:
    ds = service.create_dataset("alice", "Каталог")
    v1 = service.upload_version("alice", ds.id, "v1.csv", csv_v1)
    service.execute_run(v1.run_id)
    v2 = service.upload_version("alice", ds.id, "v2.csv", csv_v2)
    assert v2.number == 2
    service.execute_run(v2.run_id)

    _, issues = service.get_report("alice", v2.run_id)
    assert any(i.rule == "R08" and i.field == "price" for i in issues)

    diff = service.get_diff("alice", v2.id)
    assert diff.counts == {"fixed": 4, "remaining": 12, "new": 2}
    assert diff.previous_version_id == v1.id

    detail = service.get_dataset("alice", ds.id)
    assert [x.number for x in detail.versions] == [1, 2]


def test_report_and_diff_conflicts(service: CheckService, csv_v1: bytes) -> None:
    ds = service.create_dataset("alice", "Каталог")
    v1 = service.upload_version("alice", ds.id, "v1.csv", csv_v1)
    with pytest.raises(Conflict) as exc:
        service.get_report("alice", v1.run_id)
    assert exc.value.code == "run_not_finished"
    with pytest.raises(Conflict) as exc:
        service.get_diff("alice", v1.id)
    assert exc.value.code == "no_previous_version"

    v2 = service.upload_version("alice", ds.id, "v2.csv", csv_v1)
    with pytest.raises(Conflict) as exc:
        service.get_diff("alice", v2.id)
    assert exc.value.code == "run_not_finished"


def test_foreign_objects_are_not_found(service: CheckService, csv_v1: bytes) -> None:
    ds = service.create_dataset("alice", "Каталог")
    v = service.upload_version("alice", ds.id, "v1.csv", csv_v1)
    service.execute_run(v.run_id)
    with pytest.raises(NotFound):
        service.get_dataset("bob", ds.id)
    with pytest.raises(NotFound):
        service.get_report("bob", v.run_id)
    with pytest.raises(NotFound):
        service.get_run("bob", v.run_id)
    with pytest.raises(NotFound):
        service.get_diff("bob", v.id)
    with pytest.raises(NotFound):
        service.upload_version("bob", ds.id, "x.csv", csv_v1)
    with pytest.raises(NotFound):
        service.get_run("alice", "00000000-0000-0000-0000-000000000000")


def test_upload_validation(service: CheckService) -> None:
    ds = service.create_dataset("alice", "Каталог")
    with pytest.raises(PayloadTooLarge):
        service.upload_version("alice", ds.id, "big.csv", b"x" * 100_001)
    with pytest.raises(InvalidFile) as exc:
        service.upload_version("alice", ds.id, "bad.csv", b"sku\nA1")
    assert exc.value.code == "missing_columns"
    assert service.get_dataset("alice", ds.id).versions == []  # битый файл не сохранён


def test_failure_is_recorded_as_failed(
    service: CheckService,
    session_factory: sessionmaker[Session],
    csv_v1: bytes,
    finished: list[tuple[str, float]],
) -> None:
    ds = service.create_dataset("alice", "Каталог")
    v = service.upload_version("alice", ds.id, "v1.csv", csv_v1)
    with session_factory.begin() as s:  # портим сохранённый файл, имитируя сбой обработки
        version = Repository(s).get_version(v.id)
        assert version is not None
        version.content = b"\xff\xfe broken"
    service.execute_run(v.run_id)
    run = service.get_run("alice", v.run_id)
    assert run.status == "failed" and run.error_code == "internal_error"
    assert finished[-1][0] == "failed"


def test_execute_unknown_run_is_noop(service: CheckService) -> None:
    service.execute_run("00000000-0000-0000-0000-000000000000")


def test_recover_interrupted_runs(service: CheckService, csv_v1: bytes) -> None:
    ds = service.create_dataset("alice", "Каталог")
    v = service.upload_version("alice", ds.id, "v1.csv", csv_v1)
    assert service.recover_interrupted() == 1
    run = service.get_run("alice", v.run_id)
    assert run.status == "failed" and run.error_code == "interrupted"
    assert service.recover_interrupted() == 0
