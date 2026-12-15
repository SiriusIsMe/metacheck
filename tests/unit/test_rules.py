"""Unit-тесты бизнес-правил R01–R09 (без БД и HTTP)."""

from __future__ import annotations

import pytest

from metacheck.domain.models import CatalogRow, Field, RuleConfig, Severity
from metacheck.domain.rules import (
    RULES,
    check_rows,
    r01_title_length,
    r02_description_length,
    r03_required_not_empty,
    r04_duplicates,
    r05_truncated,
    r06_brand_consistency,
    r07_cyrillic_in_en,
    r09_keywords,
)

CFG = RuleConfig()

BASE = {
    "sku": "A1",
    "brand": "Samsung",
    Field.TITLE_RU: "Холодильник Samsung RB34 купить в Ереване",
    Field.DESCRIPTION_RU: (
        "Холодильник Samsung RB34 с No Frost. Доставка по Еревану, гарантия 2 года."
    ),
    Field.KEYWORDS_RU: "холодильник, samsung",
    Field.TITLE_EN: "Samsung RB34 refrigerator buy in Yerevan",
    Field.DESCRIPTION_EN: (
        "Samsung RB34 refrigerator with No Frost. Delivery in Yerevan, 2-year warranty."
    ),
    Field.KEYWORDS_EN: "fridge, samsung",
}


def row(n: int = 2, **overrides: str) -> CatalogRow:
    values = {str(k): v for k, v in BASE.items()}
    values.update({str(k): v for k, v in overrides.items()})
    return CatalogRow(row_number=n, sku=values["sku"], values=values)


def test_valid_row_has_no_issues() -> None:
    issues, summary = check_rows([row()])
    assert issues == []
    assert summary.as_dict() == {"total_rows": 1, "errors": 0, "warnings": 0, "by_rule": {}}


# --- R01 / R02: длина ---
@pytest.mark.parametrize(("length", "expected"), [(29, 1), (30, 0), (60, 0), (61, 1)])
def test_r01_title_length_boundaries(length: int, expected: int) -> None:
    issues = r01_title_length([row(**{Field.TITLE_EN: "x" * length})], CFG)
    assert len(issues) == expected
    if expected:
        assert issues[0].severity is Severity.WARNING
        assert issues[0].field == Field.TITLE_EN


@pytest.mark.parametrize(("length", "expected"), [(69, 1), (70, 0), (160, 0), (161, 1)])
def test_r02_description_length_boundaries(length: int, expected: int) -> None:
    issues = r02_description_length([row(**{Field.DESCRIPTION_RU: "я" * length})], CFG)
    assert len(issues) == expected


def test_length_rules_skip_empty_fields() -> None:
    r = row(**{Field.TITLE_EN: "", Field.DESCRIPTION_EN: ""})
    assert r01_title_length([r], CFG) == []
    assert r02_description_length([r], CFG) == []


def test_length_thresholds_are_configurable() -> None:
    cfg = RuleConfig(title_min=1, title_max=5)
    assert len(r01_title_length([row()], cfg)) == 2  # и RU, и EN длиннее 5


# --- R03: пустые поля ---
def test_r03_reports_each_empty_required_field() -> None:
    issues = r03_required_not_empty([row(**{Field.TITLE_EN: "", Field.DESCRIPTION_RU: ""})], CFG)
    assert {i.field for i in issues} == {Field.TITLE_EN, Field.DESCRIPTION_RU}
    assert all(i.severity is Severity.ERROR for i in issues)


def test_r03_keywords_are_optional() -> None:
    assert r03_required_not_empty([row(**{Field.KEYWORDS_EN: ""})], CFG) == []


# --- R04: дубли ---
def test_r04_duplicates_case_insensitive_and_names_other_skus() -> None:
    a = row(2, sku="A1")
    b = row(3, sku="B2", **{Field.TITLE_EN: BASE[Field.TITLE_EN].upper()})
    issues = [i for i in r04_duplicates([a, b], CFG) if i.field == Field.TITLE_EN]
    assert {i.sku for i in issues} == {"A1", "B2"}
    assert "B2" in next(i for i in issues if i.sku == "A1").message


def test_r04_message_is_capped() -> None:
    rows = [row(n, sku=f"S{n}") for n in range(2, 12)]  # 10 одинаковых товаров
    msg = next(i.message for i in r04_duplicates(rows, CFG) if i.sku == "S2")
    assert msg.endswith("и ещё 4") and msg.count(",") == 4


def test_r04_unique_values_and_empty_values_are_ignored() -> None:
    a = row(2, sku="A1", **{Field.TITLE_EN: "", Field.TITLE_RU: "один заголовок"})
    b = row(3, sku="B2", **{Field.TITLE_EN: "", Field.TITLE_RU: "другой заголовок"})
    fields = {i.field for i in r04_duplicates([a, b], CFG)}
    assert Field.TITLE_EN not in fields and Field.TITLE_RU not in fields


# --- R05: обрезанный текст ---
@pytest.mark.parametrize(
    ("text", "hit"),
    [
        ("Washing machine LG buy in Yere", True),
        ("Washing machine LG buy in yerev", True),
        ("Стиральная машина купить в Ерев", True),
        ("Washing machine LG buy in Yerevan", False),
        ("Washing machine LG buy in Ye", False),  # короче минимального префикса
        ("Iron with warranty...", True),
        ("Iron with warranty…", True),
        ("", False),
        ("!!!", False),
    ],
)
def test_r05_truncated(text: str, hit: bool) -> None:
    issues = r05_truncated([row(**{Field.TITLE_EN: text})], CFG)
    assert any(i.field == Field.TITLE_EN for i in issues) is hit


def test_r05_message_suggests_full_word() -> None:
    issues = r05_truncated([row(**{Field.TITLE_EN: "Buy fridge in Yere"})], CFG)
    assert "Yerevan" in issues[0].message


# --- R06: бренд ---
def test_r06_brand_in_en_but_not_in_ru() -> None:
    r = row(**{Field.TITLE_RU: "Холодильник купить в Ереване"})
    issues = r06_brand_consistency([r], CFG)
    assert len(issues) == 1 and "отсутствует в RU" in issues[0].message


def test_r06_brand_lost_in_en() -> None:
    r = row(**{Field.TITLE_EN: "Refrigerator buy in Yerevan"})
    issues = r06_brand_consistency([r], CFG)
    assert len(issues) == 1 and "потерян в EN" in issues[0].message


@pytest.mark.parametrize("missing", ["brand", Field.TITLE_RU, Field.TITLE_EN])
def test_r06_skipped_without_data(missing: str) -> None:
    assert r06_brand_consistency([row(**{missing: ""})], CFG) == []


# --- R07: кириллица в EN ---
def test_r07_cyrillic_in_each_en_field() -> None:
    r = row(
        **{
            Field.TITLE_EN: "Холодильник",
            Field.DESCRIPTION_EN: "ok text",
            Field.KEYWORDS_EN: "fridge, ёлка",
        }
    )
    assert {i.field for i in r07_cyrillic_in_en([r], CFG)} == {Field.TITLE_EN, Field.KEYWORDS_EN}


# --- R09: ключевые слова ---
def test_r09_empty_and_duplicate_items() -> None:
    issues = r09_keywords([row(**{Field.KEYWORDS_RU: "a, , A"})], CFG)
    assert len(issues) == 1
    assert "пустой элемент" in issues[0].message and "повторяющиеся" in issues[0].message


def test_r09_too_many_items() -> None:
    value = ", ".join(f"k{i}" for i in range(16))
    issues = r09_keywords([row(**{Field.KEYWORDS_EN: value})], CFG)
    assert "больше 15" in issues[0].message


def test_r09_empty_field_is_fine() -> None:
    assert r09_keywords([row(**{Field.KEYWORDS_EN: ""})], CFG) == []


# --- агрегирование ---
def test_registry_has_stable_rule_codes() -> None:
    assert list(RULES) == ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R09"]


def test_check_rows_sorts_and_summarizes() -> None:
    rows = [row(3, sku="B", **{Field.TITLE_EN: ""}), row(2, sku="A", **{Field.TITLE_EN: "Yere"})]
    issues, summary = check_rows(rows)
    assert [i.row_number for i in issues] == sorted(i.row_number for i in issues)
    assert summary.errors == sum(1 for i in issues if i.severity is Severity.ERROR)
    assert summary.warnings == len(issues) - summary.errors
    assert summary.by_rule["R03"] == 1
