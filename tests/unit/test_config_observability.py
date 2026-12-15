"""Unit-тесты конфигурации, JSON-логов и метрик."""

from __future__ import annotations

import json
import logging

from metacheck.api.observability import JsonFormatter, Metrics, request_id_var
from metacheck.config import Settings


def test_token_owners_parsing_ignores_garbage() -> None:
    s = Settings(api_tokens="t1:alice, t2:bob,broken,:x,y:", database_url="postgresql://x")
    assert s.token_owners() == {"t1": "alice", "t2": "bob"}


def test_max_upload_bytes() -> None:
    assert Settings(max_upload_mb=1, database_url="postgresql://x").max_upload_bytes == 1048576


def test_json_formatter_includes_request_id_and_extra() -> None:
    record = logging.LogRecord("t", logging.INFO, "f", 1, "hello %s", ("world",), None)
    record.run_id = "r1"
    token = request_id_var.set("req-1")
    try:
        payload = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert payload["msg"] == "hello world"
    assert payload["request_id"] == "req-1"
    assert payload["run_id"] == "r1"


def test_json_formatter_exception() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        record = logging.LogRecord("t", logging.ERROR, "f", 1, "x", None, sys.exc_info())
    assert "ValueError" in json.loads(JsonFormatter().format(record))["exc"]


def test_metrics_render() -> None:
    m = Metrics()
    m.observe_request("/health", 200, 0.01)
    m.observe_request("/x", 404, 0.02)
    m.observe_run("done", 0.5)
    text = m.render()
    assert 'metacheck_http_requests_total{route="/health",class="2xx"} 1' in text
    assert 'metacheck_http_requests_total{route="/x",class="4xx"} 1' in text
    assert 'metacheck_check_runs_total{status="done"} 1' in text
    assert "metacheck_check_run_seconds_count 1" in text
