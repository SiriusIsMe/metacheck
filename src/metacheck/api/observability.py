"""Структурированные логи с request_id и простые метрики в формате Prometheus."""

from __future__ import annotations

import contextvars
import json
import logging
import threading
from collections import defaultdict
from datetime import UTC, datetime

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)

_STD_ATTRS = set(logging.LogRecord("", 0, "", 0, "", None, None).__dict__) | {"message"}


class JsonFormatter(logging.Formatter):
    """Одна строка JSON на событие. Содержимое файлов и токены в логи не пишем (NFR-005)."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": request_id_var.get(),
        }
        for key, value in record.__dict__.items():
            if key not in _STD_ATTRS and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    logging.getLogger("uvicorn.access").disabled = True  # свой access-лог с request_id


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.requests: dict[tuple[str, str], int] = defaultdict(int)
        self.request_seconds_sum = 0.0
        self.request_count = 0
        self.runs: dict[str, int] = defaultdict(int)
        self.run_seconds_sum = 0.0

    def observe_request(self, route: str, status: int, seconds: float) -> None:
        with self._lock:
            self.requests[(route, f"{status // 100}xx")] += 1
            self.request_seconds_sum += seconds
            self.request_count += 1

    def observe_run(self, status: str, seconds: float) -> None:
        with self._lock:
            self.runs[status] += 1
            self.run_seconds_sum += seconds

    def render(self) -> str:
        with self._lock:
            lines = ["# TYPE metacheck_http_requests_total counter"]
            for (route, cls), n in sorted(self.requests.items()):
                lines.append(f'metacheck_http_requests_total{{route="{route}",class="{cls}"}} {n}')
            lines += [
                "# TYPE metacheck_http_request_seconds summary",
                f"metacheck_http_request_seconds_sum {self.request_seconds_sum:.6f}",
                f"metacheck_http_request_seconds_count {self.request_count}",
                "# TYPE metacheck_check_runs_total counter",
            ]
            for status, n in sorted(self.runs.items()):
                lines.append(f'metacheck_check_runs_total{{status="{status}"}} {n}')
            lines += [
                "# TYPE metacheck_check_run_seconds summary",
                f"metacheck_check_run_seconds_sum {self.run_seconds_sum:.6f}",
                f"metacheck_check_run_seconds_count {sum(self.runs.values())}",
            ]
            return "\n".join(lines) + "\n"
