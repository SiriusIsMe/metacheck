"""Предметные типы: строка каталога, найденная проблема, конфигурация правил.

Модуль не зависит от БД, HTTP и файловой системы.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class Field(StrEnum):
    TITLE_RU = "meta_title_ru"
    DESCRIPTION_RU = "meta_description_ru"
    KEYWORDS_RU = "meta_keywords_ru"
    TITLE_EN = "meta_title_en"
    DESCRIPTION_EN = "meta_description_en"
    KEYWORDS_EN = "meta_keywords_en"


SKU_COLUMN = "sku"
BRAND_COLUMN = "brand"
REQUIRED_COLUMNS: tuple[str, ...] = (SKU_COLUMN, *(f.value for f in Field))

# Столбцы, которые разрешено менять между версиями (эталон — RU, правим только EN).
EDITABLE_COLUMNS: frozenset[str] = frozenset(
    {Field.TITLE_EN.value, Field.DESCRIPTION_EN.value, Field.KEYWORDS_EN.value}
)


@dataclass(frozen=True, slots=True)
class CatalogRow:
    """Одна строка выгрузки. row_number — номер строки в файле (заголовок = 1)."""

    row_number: int
    sku: str
    values: dict[str, str]

    def get(self, column: str) -> str:
        return self.values.get(column, "")


@dataclass(frozen=True, slots=True)
class Issue:
    rule: str
    severity: Severity
    sku: str
    row_number: int
    field: str
    message: str

    @property
    def key(self) -> tuple[str, str, str]:
        """Ключ для сравнения версий: одна и та же проблема у того же товара и поля."""
        return (self.sku, self.rule, self.field)


@dataclass(frozen=True, slots=True)
class RuleConfig:
    """Пороги правил. Значения по умолчанию — допущения (см. docs/product/brief.md)."""

    title_min: int = 30
    title_max: int = 60
    description_min: int = 70
    description_max: int = 160
    keywords_max_items: int = 15
    # Слова, обрезанный конец которых считается ошибкой (R05), напр. "Yere" вместо "Yerevan".
    canonical_words: tuple[str, ...] = (
        "Yerevan",
        "Armenia",
        "delivery",
        "warranty",
        "Ереван",
        "Армения",
        "доставка",
        "гарантия",
    )
    truncation_min_prefix: int = 3


@dataclass(slots=True)
class CheckSummary:
    total_rows: int = 0
    errors: int = 0
    warnings: int = 0
    by_rule: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_issues(cls, total_rows: int, issues: list[Issue]) -> CheckSummary:
        summary = cls(total_rows=total_rows)
        for issue in issues:
            if issue.severity is Severity.ERROR:
                summary.errors += 1
            else:
                summary.warnings += 1
            summary.by_rule[issue.rule] = summary.by_rule.get(issue.rule, 0) + 1
        return summary

    def as_dict(self) -> dict[str, object]:
        return {
            "total_rows": self.total_rows,
            "errors": self.errors,
            "warnings": self.warnings,
            "by_rule": dict(sorted(self.by_rule.items())),
        }
