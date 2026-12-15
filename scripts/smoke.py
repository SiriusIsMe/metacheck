"""Smoke-тест развёрнутого сервиса: health, ready, полный сценарий загрузки и отчёта.

python scripts/smoke.py --url http://localhost:8000 --token <API-токен>
Код возврата 0 — сервис работоспособен; 1 — нет (используется в CD для отката).
"""

from __future__ import annotations

import argparse
import os
import time

from _common import ROOT, fail, http, log


def wait_ready(url: str, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            status, _ = http("GET", f"{url}/ready", timeout=3)
            if status == 200:
                return
        except OSError:
            pass
        time.sleep(2)
    fail(f"/ready не ответил 200 за {timeout} с")


def run(url: str, token: str, timeout: float) -> None:
    wait_ready(url, timeout)
    status, health = http("GET", f"{url}/health")
    if status != 200:
        fail(f"/health -> {status}")
    log(f"health ok, version={health.get('version')}")

    status, _ = http("POST", f"{url}/api/v1/datasets", body={"name": "x"})
    if status != 401:
        fail(f"запрос без токена должен давать 401, получено {status}")

    status, ds = http("POST", f"{url}/api/v1/datasets", token, body={"name": "smoke"})
    if status != 201:
        fail(f"создание набора -> {status} {ds}")
    content = (ROOT / "tests" / "data" / "catalog_v1.csv").read_bytes()
    status, ver = http(
        "POST", f"{url}/api/v1/datasets/{ds['id']}/versions", token, file=("v1.csv", content)
    )
    if status != 202:
        fail(f"загрузка -> {status} {ver}")

    run_url = f"{url}/api/v1/runs/{ver['run_id']}"
    for _ in range(30):
        status, run_info = http("GET", run_url, token)
        if run_info and run_info.get("status") in ("done", "failed"):
            break
        time.sleep(1)
    if not run_info or run_info.get("status") != "done":
        fail(f"проверка не завершилась: {run_info}")
    status, report = http("GET", f"{run_url}/report", token)
    if status != 200 or not report["issues"]:
        fail(f"отчёт -> {status}")
    log(f"SMOKE PASS: {len(report['issues'])} проблем, сводка {run_info['summary']}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url", default=os.environ.get("SMOKE_URL", "http://localhost:8000"))
    p.add_argument("--token", default=os.environ.get("SMOKE_TOKEN", "dev-token"))
    p.add_argument("--timeout", type=float, default=float(os.environ.get("SMOKE_TIMEOUT", "90")))
    a = p.parse_args()
    run(a.url.rstrip("/"), a.token, a.timeout)
