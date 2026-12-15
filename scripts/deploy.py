"""Развёртывание образа на тестовом стенде с автоматическим откатом.

  python scripts/deploy.py --image ghcr.io/<owner>/metacheck:<sha>   # деплой
  python scripts/deploy.py --rollback                                  # откат на предыдущий

Шаги: pull -> миграции -> up -> smoke. Если smoke падает — возврат к предыдущему образу
и повторный smoke. История деплоев — ~/.metacheck-deploy/journal.jsonl (копия —
deploy/journal.jsonl для артефакта CI), состояние — ~/.metacheck-deploy/state.json.
Секреты (POSTGRES_PASSWORD, API_TOKENS, SMOKE_TOKEN) берутся из окружения, не из файлов.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from _common import ROOT, compose, log

# Состояние хранится вне рабочей копии: actions/checkout очищает неотслеживаемые файлы.
STATE_DIR = Path(os.environ.get("DEPLOY_STATE_DIR") or Path.home() / ".metacheck-deploy")
STATE = STATE_DIR / "state.json"
JOURNAL = STATE_DIR / "journal.jsonl"
PROJECT = os.environ.get("DEPLOY_PROJECT", "metacheck-test")
PORT = os.environ.get("APP_PORT", "8080")


def load_state() -> dict[str, Any]:
    return json.loads(STATE.read_text()) if STATE.exists() else {"current": None, "previous": None}


def save_state(state: dict[str, Any]) -> None:
    STATE_DIR.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2))


def journal(event: dict[str, Any]) -> None:
    STATE_DIR.mkdir(exist_ok=True)
    event = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **event}
    with JOURNAL.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    (ROOT / "deploy").mkdir(exist_ok=True)
    shutil.copy(JOURNAL, ROOT / "deploy" / "journal.jsonl")
    log(f"journal: {event}")


def apply(image: str) -> bool:
    env = {
        "APP_IMAGE": image,
        "APP_PORT": PORT,
        "APP_VERSION": image.rsplit(":", 1)[-1],
        "DB_BIND": os.environ.get("DB_BIND", "127.0.0.1:5433"),  # не конфликтует с dev-БД
    }
    try:
        if "/" in image:  # образ из registry; локальный тег (metacheck:dev) не тянем
            compose(PROJECT, "pull", "app", env=env)
        compose(PROJECT, "up", "-d", "--no-build", "--wait", "db", env=env)
        compose(PROJECT, "run", "--rm", "--no-deps", "migrate", env=env)
        compose(PROJECT, "up", "-d", "--no-build", "--wait", "app", env=env)
    except subprocess.CalledProcessError as exc:
        log(f"compose failed: {exc}")
        return False
    smoke = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "smoke.py"), "--url", f"http://localhost:{PORT}"],
        check=False,
    )
    return smoke.returncode == 0


def deploy(image: str) -> int:
    state = load_state()
    log(f"deploy {image} (current: {state['current']})")
    if apply(image):
        save_state({"current": image, "previous": state["current"]})
        journal({"action": "deploy", "image": image, "result": "success"})
        return 0
    journal({"action": "deploy", "image": image, "result": "failed"})
    if state["current"]:
        log(f"rolling back to {state['current']}")
        ok = apply(state["current"])
        result = "success" if ok else "failed"
        journal({"action": "auto-rollback", "image": state["current"], "result": result})
    return 1


def rollback() -> int:
    state = load_state()
    if not state["previous"]:
        log("нет предыдущей версии для отката")
        return 1
    target = state["previous"]
    ok = apply(target)
    journal({"action": "rollback", "image": target, "result": "success" if ok else "failed"})
    if ok:
        save_state({"current": target, "previous": state["current"]})
    return 0 if ok else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--image")
    g.add_argument("--rollback", action="store_true")
    a = p.parse_args()
    sys.exit(rollback() if a.rollback else deploy(a.image))
