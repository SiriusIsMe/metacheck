"""Нагрузочный тест NFR-001 без внешних зависимостей.

  python scripts/loadtest.py --url http://localhost:8080 --token <токен> --rps 20 --duration 120

Готовит набор с проверенной версией, затем с заданной частотой запрашивает статус
и отчёт (80% / 20%) и печатает p50/p95/p99 и долю ошибок. Результат — JSON в
docs/quality/results/ для отчёта по НФТ (сырые данные).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from _common import ROOT, fail, http, log


def prepare(url: str, token: str) -> str:
    _, ds = http("POST", f"{url}/api/v1/datasets", token, body={"name": "loadtest"})
    content = (ROOT / "tests" / "data" / "catalog_v1.csv").read_bytes()
    status, ver = http(
        "POST", f"{url}/api/v1/datasets/{ds['id']}/versions", token, file=("v1.csv", content)
    )
    if status != 202:
        fail(f"не удалось подготовить данные: {status} {ver}")
    for _ in range(30):
        _, run = http("GET", f"{url}/api/v1/runs/{ver['run_id']}", token)
        if run["status"] == "done":
            return str(ver["run_id"])
        time.sleep(1)
    fail("проверка для нагрузочного теста не завершилась")
    return ""


def big_csv(rows: int) -> bytes:
    """Синтетическая выгрузка на N строк из демо-файла (разные sku)."""
    lines = (ROOT / "tests" / "data" / "catalog_v1.csv").read_text(encoding="utf-8").splitlines()
    header, body = lines[0], lines[1:]
    out = [header] + [body[i % len(body)].replace("ZZ-", f"L{i}-", 1) for i in range(rows)]
    return "\n".join(out).encode("utf-8")


def measure_check(url: str, token: str, rows: int) -> float:
    """NFR-002: время от загрузки файла на N строк до статуса done."""
    _, ds = http("POST", f"{url}/api/v1/datasets", token, body={"name": f"perf-{rows}"})
    started = time.perf_counter()
    status, ver = http(
        "POST",
        f"{url}/api/v1/datasets/{ds['id']}/versions",
        token,
        file=(f"{rows}.csv", big_csv(rows)),
        timeout=60,
    )
    if status != 202:
        fail(f"загрузка большого файла: {status} {ver}")
    while time.perf_counter() - started < 120:
        _, run = http("GET", f"{url}/api/v1/runs/{ver['run_id']}", token)
        if run["status"] in ("done", "failed"):
            break
        time.sleep(0.2)
    elapsed = time.perf_counter() - started
    log(f"check of {rows} rows: {run['status']} in {elapsed:.2f} s")
    return round(elapsed, 2)


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--url", default=os.environ.get("SMOKE_URL", "http://localhost:8080"))
    p.add_argument("--token", default=os.environ.get("SMOKE_TOKEN", "dev-token"))
    p.add_argument("--rps", type=float, default=20)
    p.add_argument("--duration", type=float, default=120)
    p.add_argument("--warmup", type=float, default=10)
    p.add_argument("--check-rows", type=int, default=5000, help="0 — не мерить NFR-002")
    a = p.parse_args()
    url = a.url.rstrip("/")

    check_seconds = measure_check(url, a.token, a.check_rows) if a.check_rows else None
    run_id = prepare(url, a.token)
    latencies: list[float] = []
    errors = 0
    lock = threading.Lock()

    def one(i: int, record: bool) -> None:
        nonlocal errors
        path = f"/api/v1/runs/{run_id}" + ("/report" if i % 5 == 0 else "")
        started = time.perf_counter()
        try:
            status, _ = http("GET", url + path, a.token, timeout=5)
            ok = status == 200
        except OSError:
            ok = False
        elapsed = (time.perf_counter() - started) * 1000
        if record:
            with lock:
                latencies.append(elapsed)
                errors += 0 if ok else 1

    interval = 1 / a.rps
    total = a.warmup + a.duration
    log(f"warmup {a.warmup}s, then {a.rps} rps for {a.duration}s")
    with ThreadPoolExecutor(max_workers=64) as pool:
        start = time.perf_counter()
        i = 0
        while (now := time.perf_counter() - start) < total:
            pool.submit(one, i, now >= a.warmup)
            i += 1
            time.sleep(max(0.0, start + i * interval - time.perf_counter()))

    if not latencies:
        fail("нет измерений")
    result = {
        "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "url": url,
        "rps_target": a.rps,
        "duration_s": a.duration,
        "requests": len(latencies),
        "rps_actual": round(len(latencies) / a.duration, 2),
        "error_rate": round(errors / len(latencies), 4),
        "p50_ms": round(statistics.median(latencies), 1),
        "p95_ms": round(percentile(latencies, 0.95), 1),
        "p99_ms": round(percentile(latencies, 0.99), 1),
        "max_ms": round(max(latencies), 1),
        "check_rows": a.check_rows,
        "check_seconds": check_seconds,
        "host": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPU",
    }
    out = ROOT / "docs" / "quality" / "results"
    out.mkdir(parents=True, exist_ok=True)
    path: Path = out / f"loadtest-{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    log(json.dumps(result, ensure_ascii=False))
    log(f"saved {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
