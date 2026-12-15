"""Сравнение версий выгрузки: запрещённые изменения (R08) и динамика проблем."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from metacheck.domain.models import (
    EDITABLE_COLUMNS,
    SKU_COLUMN,
    CatalogRow,
    Issue,
    Severity,
)

HEADER_SKU = "*"


def forbidden_changes(previous: Sequence[CatalogRow], current: Sequence[CatalogRow]) -> list[Issue]:
    """R08: между версиями можно менять только EN-мета-теги; остальное — нарушение."""
    issues: list[Issue] = []
    prev_by_sku = {r.sku: r for r in previous}
    cur_by_sku = {r.sku: r for r in current}

    prev_cols = set().union(*(r.values.keys() for r in previous)) if previous else set()
    cur_cols = set().union(*(r.values.keys() for r in current)) if current else set()
    for col in sorted(prev_cols ^ cur_cols):
        action = "удалён" if col in prev_cols else "добавлен"
        issues.append(Issue("R08", Severity.ERROR, HEADER_SKU, 1, col, f"Столбец {action}"))

    protected = sorted((prev_cols & cur_cols) - EDITABLE_COLUMNS - {SKU_COLUMN})
    for row in current:
        old = prev_by_sku.get(row.sku)
        if old is None:
            issues.append(
                Issue("R08", Severity.WARNING, row.sku, row.row_number, SKU_COLUMN, "Новый товар")
            )
            continue
        for col in protected:
            if old.get(col) != row.get(col):
                issues.append(
                    Issue(
                        "R08",
                        Severity.ERROR,
                        row.sku,
                        row.row_number,
                        col,
                        f"Изменён запрещённый столбец: {old.get(col)!r} -> {row.get(col)!r}",
                    )
                )
    for sku, old in prev_by_sku.items():
        if sku not in cur_by_sku:
            issues.append(
                Issue("R08", Severity.WARNING, sku, old.row_number, SKU_COLUMN, "Товар удалён")
            )
    return issues


@dataclass(frozen=True, slots=True)
class VersionDiff:
    fixed: list[Issue]
    remaining: list[Issue]
    new: list[Issue]

    def counts(self) -> dict[str, int]:
        return {"fixed": len(self.fixed), "remaining": len(self.remaining), "new": len(self.new)}


def compare_issues(previous: Sequence[Issue], current: Sequence[Issue]) -> VersionDiff:
    """Проблема считается той же, если совпадают товар, правило и поле."""
    prev_keys = {i.key for i in previous}
    cur_keys = {i.key for i in current}
    return VersionDiff(
        fixed=[i for i in previous if i.key not in cur_keys],
        remaining=[i for i in current if i.key in prev_keys],
        new=[i for i in current if i.key not in prev_keys],
    )
