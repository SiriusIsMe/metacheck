"""Правила проверки мета-тегов. Каждое правило — чистая функция над набором строк.

Коды правил стабильны: на них ссылаются отчёты, тесты и документация
(docs/requirements/stories.md, раздел «Бизнес-правила»).
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Sequence

from metacheck.domain.models import (
    BRAND_COLUMN,
    CatalogRow,
    CheckSummary,
    Field,
    Issue,
    RuleConfig,
    Severity,
)

Rule = Callable[[Sequence[CatalogRow], RuleConfig], list[Issue]]

TITLE_FIELDS = (Field.TITLE_RU, Field.TITLE_EN)
DESCRIPTION_FIELDS = (Field.DESCRIPTION_RU, Field.DESCRIPTION_EN)
REQUIRED_TEXT_FIELDS = (*TITLE_FIELDS, *DESCRIPTION_FIELDS)
EN_FIELDS = (Field.TITLE_EN, Field.DESCRIPTION_EN, Field.KEYWORDS_EN)
KEYWORD_FIELDS = (Field.KEYWORDS_RU, Field.KEYWORDS_EN)

CYRILLIC = re.compile(r"[А-Яа-яЁё]")
WORD = re.compile(r"[\wЁё-]+", re.UNICODE)
ELLIPSIS = ("...", "…")
DUPLICATES_SHOWN = 5  # в сообщении R04 — не больше 5 других sku, чтобы отчёт не разрастался


def _issue(row: CatalogRow, rule: str, severity: Severity, field: str, message: str) -> Issue:
    return Issue(rule, severity, row.sku, row.row_number, field, message)


def _length_rule(
    code: str, fields: Sequence[Field], low: int, high: int, rows: Sequence[CatalogRow]
) -> list[Issue]:
    issues: list[Issue] = []
    for row in rows:
        for f in fields:
            value = row.get(f)
            if not value:
                continue  # пустые поля — зона R03
            n = len(value)
            if n < low or n > high:
                issues.append(
                    _issue(row, code, Severity.WARNING, f, f"Длина {n}, ожидается {low}–{high}")
                )
    return issues


def r01_title_length(rows: Sequence[CatalogRow], cfg: RuleConfig) -> list[Issue]:
    return _length_rule("R01", TITLE_FIELDS, cfg.title_min, cfg.title_max, rows)


def r02_description_length(rows: Sequence[CatalogRow], cfg: RuleConfig) -> list[Issue]:
    return _length_rule("R02", DESCRIPTION_FIELDS, cfg.description_min, cfg.description_max, rows)


def r03_required_not_empty(rows: Sequence[CatalogRow], cfg: RuleConfig) -> list[Issue]:
    return [
        _issue(row, "R03", Severity.ERROR, f, "Обязательное поле пустое")
        for row in rows
        for f in REQUIRED_TEXT_FIELDS
        if not row.get(f)
    ]


def r04_duplicates(rows: Sequence[CatalogRow], cfg: RuleConfig) -> list[Issue]:
    """Одинаковый Title или Description у разных товаров (сравнение без учёта регистра)."""
    issues: list[Issue] = []
    for f in REQUIRED_TEXT_FIELDS:
        groups: dict[str, list[CatalogRow]] = defaultdict(list)
        for row in rows:
            value = row.get(f)
            if value:
                groups[value.casefold()].append(row)
        for same in groups.values():
            if len(same) < 2:
                continue
            for row in same:
                others = [r.sku for r in same if r is not row]
                shown = ", ".join(others[:DUPLICATES_SHOWN])
                if len(others) > DUPLICATES_SHOWN:
                    shown += f" и ещё {len(others) - DUPLICATES_SHOWN}"
                issues.append(
                    _issue(row, "R04", Severity.ERROR, f, f"Совпадает с товарами: {shown}")
                )
    return issues


def _truncated_word(value: str, cfg: RuleConfig) -> str | None:
    """Последнее слово — обрезанное начало канонического слова ("Yere" -> "Yerevan")."""
    words = WORD.findall(value)
    if not words:
        return None
    last = words[-1]
    if len(last) < cfg.truncation_min_prefix:
        return None
    for canon in cfg.canonical_words:
        if len(last) < len(canon) and canon.casefold().startswith(last.casefold()):
            return canon
    return None


def r05_truncated(rows: Sequence[CatalogRow], cfg: RuleConfig) -> list[Issue]:
    issues: list[Issue] = []
    for row in rows:
        for f in REQUIRED_TEXT_FIELDS:
            value = row.get(f)
            if not value:
                continue
            if value.endswith(ELLIPSIS):
                issues.append(_issue(row, "R05", Severity.ERROR, f, "Текст обрезан многоточием"))
                continue
            canon = _truncated_word(value, cfg)
            if canon:
                issues.append(
                    _issue(row, "R05", Severity.ERROR, f, f"Слово обрезано, ожидается {canon!r}")
                )
    return issues


def r06_brand_consistency(rows: Sequence[CatalogRow], cfg: RuleConfig) -> list[Issue]:
    """Бренд в EN Title должен быть тогда и только тогда, когда он есть в RU Title (эталон)."""
    issues: list[Issue] = []
    for row in rows:
        brand = row.get(BRAND_COLUMN)
        title_ru, title_en = row.get(Field.TITLE_RU), row.get(Field.TITLE_EN)
        if not brand or not title_ru or not title_en:
            continue
        in_ru = brand.casefold() in title_ru.casefold()
        in_en = brand.casefold() in title_en.casefold()
        if in_en and not in_ru:
            msg = f"Бренд {brand!r} есть в EN, но отсутствует в RU-эталоне"
            issues.append(_issue(row, "R06", Severity.WARNING, Field.TITLE_EN, msg))
        elif in_ru and not in_en:
            msg = f"Бренд {brand!r} есть в RU-эталоне, но потерян в EN"
            issues.append(_issue(row, "R06", Severity.WARNING, Field.TITLE_EN, msg))
    return issues


def r07_cyrillic_in_en(rows: Sequence[CatalogRow], cfg: RuleConfig) -> list[Issue]:
    return [
        _issue(row, "R07", Severity.ERROR, f, "Кириллица в английском поле")
        for row in rows
        for f in EN_FIELDS
        if CYRILLIC.search(row.get(f))
    ]


def r09_keywords(rows: Sequence[CatalogRow], cfg: RuleConfig) -> list[Issue]:
    issues: list[Issue] = []
    for row in rows:
        for f in KEYWORD_FIELDS:
            value = row.get(f)
            if not value:
                continue
            items = [k.strip() for k in value.split(",")]
            problems: list[str] = []
            if any(not k for k in items):
                problems.append("пустой элемент")
            normalized = [k.casefold() for k in items if k]
            if len(set(normalized)) != len(normalized):
                problems.append("повторяющиеся ключевые слова")
            if len(items) > cfg.keywords_max_items:
                problems.append(f"больше {cfg.keywords_max_items} ключевых слов")
            if problems:
                issues.append(_issue(row, "R09", Severity.WARNING, f, "; ".join(problems)))
    return issues


RULES: dict[str, Rule] = {
    "R01": r01_title_length,
    "R02": r02_description_length,
    "R03": r03_required_not_empty,
    "R04": r04_duplicates,
    "R05": r05_truncated,
    "R06": r06_brand_consistency,
    "R07": r07_cyrillic_in_en,
    "R09": r09_keywords,
}


def check_rows(
    rows: Sequence[CatalogRow], cfg: RuleConfig | None = None
) -> tuple[list[Issue], CheckSummary]:
    """Применить все правила к набору строк. R08 считается отдельно (нужна прошлая версия)."""
    config = cfg or RuleConfig()
    issues = [issue for rule in RULES.values() for issue in rule(rows, config)]
    issues.sort(key=lambda i: (i.row_number, i.rule, i.field))
    return issues, CheckSummary.from_issues(len(rows), issues)
