"""Разбор CSV-выгрузки каталога в предметные строки."""

from __future__ import annotations

import csv
import io

from metacheck.domain.models import REQUIRED_COLUMNS, SKU_COLUMN, CatalogRow


class ParseError(Exception):
    """Файл нельзя проверить: неверная кодировка, нет столбцов, дубли SKU и т.п."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def detect_delimiter(header_line: str) -> str:
    """Excel с русской локалью сохраняет CSV через ';', остальные — через ','."""
    return ";" if header_line.count(";") > header_line.count(",") else ","


def decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ParseError("bad_encoding", "Файл должен быть в кодировке UTF-8") from exc


def parse_catalog(content: bytes, max_rows: int = 50_000) -> list[CatalogRow]:
    text = decode(content)
    if not text.strip():
        raise ParseError("empty_file", "Файл пустой")

    first_line = text.splitlines()[0]
    reader = csv.DictReader(io.StringIO(text), delimiter=detect_delimiter(first_line))
    header = [h.strip() for h in (reader.fieldnames or [])]
    reader.fieldnames = header

    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise ParseError("missing_columns", f"Нет обязательных столбцов: {', '.join(missing)}")

    rows: list[CatalogRow] = []
    seen: dict[str, int] = {}
    for index, raw in enumerate(reader, start=2):
        if len(rows) >= max_rows:
            raise ParseError("too_many_rows", f"Больше {max_rows} строк в одном файле")
        values = {k: (v or "").strip() for k, v in raw.items() if k is not None}
        sku = values.get(SKU_COLUMN, "")
        if not sku:
            raise ParseError("empty_sku", f"Пустой sku в строке {index}")
        if sku in seen:
            raise ParseError(
                "duplicate_sku", f"sku {sku!r} повторяется в строках {seen[sku]} и {index}"
            )
        seen[sku] = index
        rows.append(CatalogRow(row_number=index, sku=sku, values=values))

    if not rows:
        raise ParseError("no_rows", "В файле нет строк с товарами")
    return rows
