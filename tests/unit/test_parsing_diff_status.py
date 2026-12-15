"""Unit-тесты разбора CSV, сравнения версий (R08) и статусов проверки."""

from __future__ import annotations

import pytest

from metacheck.domain.diff import HEADER_SKU, compare_issues, forbidden_changes
from metacheck.domain.models import REQUIRED_COLUMNS, CatalogRow, Issue, Severity
from metacheck.domain.parsing import ParseError, detect_delimiter, parse_catalog
from metacheck.domain.rules import check_rows
from metacheck.domain.statuses import InvalidTransition, RunStatus, is_final, transition

HEADER = ",".join(REQUIRED_COLUMNS)


def csv_bytes(*lines: str, header: str = HEADER, sep: str = ",") -> bytes:
    return "\n".join([header.replace(",", sep), *lines]).encode("utf-8")


# --- parsing ---
def test_parse_demo_file(csv_v1: bytes) -> None:
    rows = parse_catalog(csv_v1)
    assert [r.sku for r in rows] == ["ZZ-1001", "ZZ-1002", "ZZ-1003", "ZZ-1004", "ZZ-1005"]
    assert rows[0].row_number == 2
    assert rows[0].get("brand") == "Samsung"


def test_parse_semicolon_and_bom() -> None:
    data = b"\xef\xbb\xbf" + csv_bytes("A1;t;d;k;T;D;K", sep=";")
    rows = parse_catalog(data)
    assert rows[0].sku == "A1" and rows[0].get("meta_title_en") == "T"


def test_detect_delimiter() -> None:
    assert detect_delimiter("a;b;c") == ";"
    assert detect_delimiter("a,b,c") == ","


@pytest.mark.parametrize(
    ("data", "code"),
    [
        ("привет".encode("cp1251"), "bad_encoding"),
        (b"   ", "empty_file"),
        (b"sku,meta_title_ru\nA1,x", "missing_columns"),
        (csv_bytes(), "no_rows"),
        (csv_bytes(",t,d,k,T,D,K"), "empty_sku"),
        (csv_bytes("A1,t,d,k,T,D,K", "A1,t,d,k,T,D,K"), "duplicate_sku"),
    ],
)
def test_parse_errors(data: bytes, code: str) -> None:
    with pytest.raises(ParseError) as exc:
        parse_catalog(data)
    assert exc.value.code == code


def test_parse_row_limit() -> None:
    data = csv_bytes("A1,t,d,k,T,D,K", "A2,t,d,k,T,D,K")
    with pytest.raises(ParseError) as exc:
        parse_catalog(data, max_rows=1)
    assert exc.value.code == "too_many_rows"


# --- diff / R08 ---
def mk(sku: str, n: int = 2, **values: str) -> CatalogRow:
    base = {"sku": sku, "price": "100", "meta_title_en": "a"}
    base.update(values)
    return CatalogRow(n, sku, base)


def test_r08_allows_editable_columns() -> None:
    assert forbidden_changes([mk("A")], [mk("A", meta_title_en="b")]) == []


def test_r08_detects_protected_change_added_and_removed_rows() -> None:
    issues = forbidden_changes([mk("A"), mk("B", 3)], [mk("A", price="1"), mk("C", 3)])
    by = {(i.sku, i.field): i for i in issues}
    assert by[("A", "price")].severity is Severity.ERROR
    assert by[("C", "sku")].message == "Новый товар"
    assert by[("B", "sku")].message == "Товар удалён"


def test_r08_detects_column_set_change() -> None:
    old = [CatalogRow(2, "A", {"sku": "A", "price": "1"})]
    new = [CatalogRow(2, "A", {"sku": "A", "stock": "5"})]
    header = {i.field: i for i in forbidden_changes(old, new) if i.sku == HEADER_SKU}
    assert header["price"].message == "Столбец удалён"
    assert header["stock"].message == "Столбец добавлен"


def test_r08_empty_inputs() -> None:
    assert forbidden_changes([], []) == []


def test_compare_issues_on_demo_versions(csv_v1: bytes, csv_v2: bytes) -> None:
    rows1, rows2 = parse_catalog(csv_v1), parse_catalog(csv_v2)
    i1, _ = check_rows(rows1)
    i2, _ = check_rows(rows2)
    diff = compare_issues(i1, i2 + forbidden_changes(rows1, rows2))
    fixed = {(i.sku, i.rule) for i in diff.fixed}
    new = {(i.sku, i.rule) for i in diff.new}
    assert ("ZZ-1002", "R05") in fixed  # Yere -> Yerevan
    assert ("ZZ-1003", "R07") in fixed  # кириллица убрана
    assert ("ZZ-1004", "R03") in fixed and ("ZZ-1004", "R01") in new  # пусто -> слишком коротко
    assert ("ZZ-1005", "R08") in new  # изменили цену
    assert diff.counts() == {"fixed": 4, "remaining": 12, "new": 2}


def test_compare_issues_key_ignores_message() -> None:
    a = Issue("R01", Severity.WARNING, "A", 2, "f", "Длина 10")
    b = Issue("R01", Severity.WARNING, "A", 5, "f", "Длина 12")
    assert compare_issues([a], [b]).counts() == {"fixed": 0, "remaining": 1, "new": 0}


# --- statuses ---
def test_happy_path_transitions() -> None:
    s = transition(RunStatus.PENDING, RunStatus.RUNNING)
    assert transition(s, RunStatus.DONE) is RunStatus.DONE
    assert transition(RunStatus.RUNNING, RunStatus.FAILED) is RunStatus.FAILED


@pytest.mark.parametrize(
    ("src", "dst"),
    [
        (RunStatus.PENDING, RunStatus.DONE),
        (RunStatus.DONE, RunStatus.RUNNING),
        (RunStatus.FAILED, RunStatus.DONE),
    ],
)
def test_invalid_transitions(src: RunStatus, dst: RunStatus) -> None:
    with pytest.raises(InvalidTransition):
        transition(src, dst)


def test_final_statuses() -> None:
    assert is_final(RunStatus.DONE) and is_final(RunStatus.FAILED)
    assert not is_final(RunStatus.PENDING)
