"""Резервная копия и восстановление БД стенда (NFR-007).

  python scripts/backup.py backup                    # -> backups/metacheck-<время>.dump
  python scripts/backup.py restore backups/<файл>    # восстановить и сверить число строк
  python scripts/backup.py counts                    # число строк по таблицам

Работает через `docker compose exec db`, поэтому pg_dump на хосте не нужен.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from _common import ROOT, compose, log

PROJECT = os.environ.get("DEPLOY_PROJECT", "metacheck-test")
DB_USER = os.environ.get("POSTGRES_USER", "metacheck")
DB_NAME = os.environ.get("POSTGRES_DB", "metacheck")
TABLES = ("datasets", "dataset_versions", "check_runs", "issues")


def counts() -> dict[str, int]:
    # имена таблиц — константы модуля, пользовательского ввода в запросе нет
    sql = " UNION ALL ".join(f"SELECT '{t}', count(*) FROM {t}" for t in TABLES)  # noqa: S608
    out = compose(
        PROJECT,
        "exec",
        "-T",
        "db",
        "psql",
        "-U",
        DB_USER,
        "-d",
        DB_NAME,
        "-At",
        "-F",
        "=",
        "-c",
        sql,
        capture=True,
    ).stdout
    result = {k: int(v) for k, v in (line.split("=") for line in out.split() if "=" in line)}
    log(f"row counts: {result}")
    return result


def backup() -> Path:
    target = ROOT / "backups" / f"metacheck-{time.strftime('%Y%m%d-%H%M%S')}.dump"
    target.parent.mkdir(exist_ok=True)
    started = time.monotonic()
    with target.open("wb") as fh:
        subprocess.run(
            [
                "docker",
                "compose",
                "-p",
                PROJECT,
                "-f",
                str(ROOT / "compose.yaml"),
                "exec",
                "-T",
                "db",
                "pg_dump",
                "-U",
                DB_USER,
                "-d",
                DB_NAME,
                "-Fc",
            ],
            stdout=fh,
            check=True,
            cwd=ROOT,
        )
    before = counts()
    target.with_suffix(".counts.json").write_text(json.dumps(before))
    log(f"backup {target.name}: {target.stat().st_size} bytes, {time.monotonic() - started:.1f} s")
    return target


def restore(path: Path) -> int:
    started = time.monotonic()
    with path.open("rb") as fh:
        subprocess.run(
            [
                "docker",
                "compose",
                "-p",
                PROJECT,
                "-f",
                str(ROOT / "compose.yaml"),
                "exec",
                "-T",
                "db",
                "pg_restore",
                "-U",
                DB_USER,
                "-d",
                DB_NAME,
                "--clean",
                "--if-exists",
            ],
            stdin=fh,
            check=True,
            cwd=ROOT,
        )
    elapsed = time.monotonic() - started
    after = counts()
    expected_file = path.with_suffix(".counts.json")
    if expected_file.exists():
        expected = json.loads(expected_file.read_text())
        ok = expected == after
        log(f"integrity {'OK' if ok else 'MISMATCH'}: expected {expected}, got {after}")
        log(f"restore took {elapsed:.1f} s")
        return 0 if ok else 1
    log(f"restore took {elapsed:.1f} s (нет .counts.json для сверки)")
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("action", choices=["backup", "restore", "counts"])
    p.add_argument("file", nargs="?")
    a = p.parse_args()
    if a.action == "backup":
        backup()
    elif a.action == "counts":
        counts()
    else:
        if not a.file:
            p.error("укажите файл резервной копии")
        sys.exit(restore(Path(a.file)))
