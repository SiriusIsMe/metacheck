"""Сквозные сценарии через HTTP API (приёмочные AT-001…AT-006 в автоматическом виде)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from metacheck.api.main import create_app
from metacheck.config import Settings

pytestmark = pytest.mark.db

ALICE = {"Authorization": "Bearer token-alice"}
BOB = {"Authorization": "Bearer token-bob"}


@pytest.fixture
def client(db_url: str, session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    settings = Settings(
        database_url=db_url,
        api_tokens="token-alice:alice,token-bob:bob",
        max_upload_mb=0.05,
        app_version="test",
    )
    with TestClient(create_app(settings)) as c:
        yield c


def upload(client: TestClient, ds_id: str, content: bytes, name: str = "v.csv") -> dict:
    r = client.post(
        f"/api/v1/datasets/{ds_id}/versions",
        headers=ALICE,
        files={"file": (name, content, "text/csv")},
    )
    assert r.status_code == 202, r.text
    return r.json()


def new_dataset(client: TestClient) -> str:
    r = client.post("/api/v1/datasets", headers=ALICE, json={"name": "Каталог"})
    assert r.status_code == 201
    return str(r.json()["id"])


def test_at001_upload_and_report(client: TestClient, csv_v1: bytes) -> None:
    """US-001 + US-002: загрузка, статус, отчёт JSON и CSV."""
    ds = new_dataset(client)
    version = upload(client, ds, csv_v1)
    # TestClient выполняет фоновую задачу до возврата ответа
    run = client.get(f"/api/v1/runs/{version['run_id']}", headers=ALICE).json()
    assert run["status"] == "done"
    assert run["summary"]["errors"] == 12

    report = client.get(f"/api/v1/runs/{version['run_id']}/report", headers=ALICE)
    assert report.status_code == 200
    rules = {i["rule"] for i in report.json()["issues"]}
    assert {"R01", "R03", "R04", "R05", "R06", "R07", "R09"} <= rules

    as_csv = client.get(f"/api/v1/runs/{version['run_id']}/report?format=csv", headers=ALICE)
    assert as_csv.headers["content-type"].startswith("text/csv")
    assert as_csv.text.splitlines()[0] == "row_number,sku,field,rule,severity,message"
    assert "Yerevan" in as_csv.text


def test_at002_reupload_and_diff(client: TestClient, csv_v1: bytes, csv_v2: bytes) -> None:
    """US-003 + US-004: повторная загрузка, сравнение и запрещённое изменение."""
    ds = new_dataset(client)
    upload(client, ds, csv_v1)
    v2 = upload(client, ds, csv_v2)
    diff = client.get(f"/api/v1/versions/{v2['id']}/diff", headers=ALICE)
    assert diff.status_code == 200
    body = diff.json()
    assert body["counts"] == {"fixed": 4, "remaining": 12, "new": 2}
    assert any(i["rule"] == "R08" and i["field"] == "price" for i in body["new"])

    detail = client.get(f"/api/v1/datasets/{ds}", headers=ALICE).json()
    assert [v["number"] for v in detail["versions"]] == [1, 2]


def test_at003_invalid_file(client: TestClient) -> None:
    ds = new_dataset(client)
    r = client.post(
        f"/api/v1/datasets/{ds}/versions",
        headers=ALICE,
        files={"file": ("bad.csv", b"sku,name\nA1,x", "text/csv")},
    )
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "missing_columns" and err["request_id"]
    assert r.headers["X-Request-ID"] == err["request_id"]


def test_at003_file_too_large(client: TestClient) -> None:
    ds = new_dataset(client)
    r = client.post(
        f"/api/v1/datasets/{ds}/versions",
        headers=ALICE,
        files={"file": ("big.csv", b"x" * 60_000, "text/csv")},
    )
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"


def test_at004_access_isolation(client: TestClient, csv_v1: bytes) -> None:
    """NFR-003: чужой отчёт неотличим от несуществующего, содержимое не раскрывается."""
    ds = new_dataset(client)
    v = upload(client, ds, csv_v1)
    for url in (
        f"/api/v1/datasets/{ds}",
        f"/api/v1/runs/{v['run_id']}",
        f"/api/v1/runs/{v['run_id']}/report",
        f"/api/v1/versions/{v['id']}/diff",
    ):
        r = client.get(url, headers=BOB)
        assert r.status_code == 404, url
        assert "ZZ-" not in r.text


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer nope"}, {"Authorization": "x"}])
def test_at005_auth_required(client: TestClient, headers: dict[str, str]) -> None:
    r = client.post("/api/v1/datasets", headers=headers, json={"name": "x"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"


def test_at006_missing_resources_and_validation(client: TestClient, csv_v1: bytes) -> None:
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/api/v1/runs/{missing}", headers=ALICE).status_code == 404
    assert client.get("/nope").json()["error"]["code"] == "not_found"
    r = client.post("/api/v1/datasets", headers=ALICE, json={"name": ""})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    ds = new_dataset(client)
    v = upload(client, ds, csv_v1)
    r = client.get(f"/api/v1/versions/{v['id']}/diff", headers=ALICE)
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_previous_version"


def test_ops_endpoints(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok", "version": "test"}
    assert client.get("/ready").json() == {"status": "ready"}
    client.get("/health")
    text = client.get("/metrics").text
    assert 'metacheck_http_requests_total{route="/health",class="2xx"}' in text


def test_ready_reports_db_unavailable(session_factory: sessionmaker[Session]) -> None:
    settings = Settings(database_url="postgresql+psycopg://x:y@127.0.0.1:1/none", api_tokens="t:a")
    with TestClient(create_app(settings)) as c:
        r = c.get("/ready")
    assert r.status_code == 503 and r.json()["error"]["code"] == "db_unavailable"


def test_unexpected_error_hides_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from metacheck.app.services import CheckService

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("secret stack detail")

    monkeypatch.setattr(CheckService, "get_run", boom)
    c = TestClient(client.app, raise_server_exceptions=False)
    r = c.get("/api/v1/runs/x", headers=ALICE)
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error"
    assert "secret" not in r.text
