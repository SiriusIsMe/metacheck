"""Общие помощники скриптов. Только стандартная библиотека — работают на macOS, Windows, Linux."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def http(
    method: str,
    url: str,
    token: str | None = None,
    body: dict[str, Any] | None = None,
    file: tuple[str, bytes] | None = None,
    timeout: float = 10,
) -> tuple[int, Any]:
    headers: dict[str, str] = {}
    data: bytes | None = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if file is not None:
        boundary = uuid.uuid4().hex
        name, content = file
        data = (
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
                "Content-Type: text/csv\r\n\r\n"
            ).encode()
            + content
            + f"\r\n--{boundary}--\r\n".encode()
        )
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            status = resp.status
    except urllib.error.HTTPError as err:
        raw, status = err.read(), err.code
    try:
        return status, json.loads(raw) if raw else None
    except json.JSONDecodeError:
        return status, raw.decode("utf-8", "replace")


def compose(
    project: str,
    *args: str,
    env: dict[str, str] | None = None,
    check: bool = True,
    capture: bool = False,
) -> subprocess.CompletedProcess[str]:
    cmd = ["docker", "compose", "-p", project, "-f", str(ROOT / "compose.yaml"), *args]
    log("$ " + " ".join(cmd))
    return subprocess.run(
        cmd,
        env={**os.environ, **(env or {})},
        check=check,
        text=True,
        capture_output=capture,
        cwd=ROOT,
    )


def fail(msg: str) -> None:
    log(f"FAIL: {msg}")
    sys.exit(1)
