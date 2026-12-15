"""Жизненный цикл проверки: pending -> running -> done | failed."""

from __future__ import annotations

from enum import StrEnum


class RunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


_ALLOWED: dict[RunStatus, frozenset[RunStatus]] = {
    RunStatus.PENDING: frozenset({RunStatus.RUNNING, RunStatus.FAILED}),
    RunStatus.RUNNING: frozenset({RunStatus.DONE, RunStatus.FAILED}),
    RunStatus.DONE: frozenset(),
    RunStatus.FAILED: frozenset(),
}


class InvalidTransition(Exception):
    pass


def transition(current: RunStatus, target: RunStatus) -> RunStatus:
    if target not in _ALLOWED[current]:
        raise InvalidTransition(f"Нельзя перейти из {current} в {target}")
    return target


def is_final(status: RunStatus) -> bool:
    return not _ALLOWED[status]
