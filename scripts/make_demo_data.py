"""Генерирует синтетические демо-выгрузки tests/data/catalog_v1.csv и catalog_v2.csv.

Данные вымышленные (не выгрузка реального магазина) и нужны для тестов, seed и демо.
"""

import csv
from pathlib import Path

HEADER = [
    "sku",
    "brand",
    "price",
    "meta_title_ru",
    "meta_description_ru",
    "meta_keywords_ru",
    "meta_title_en",
    "meta_description_en",
    "meta_keywords_en",
]

GOOD = {
    "sku": "ZZ-1001",
    "brand": "Samsung",
    "price": "389000",
    "meta_title_ru": "Холодильник Samsung RB34 купить в Ереване",
    "meta_description_ru": "Холодильник Samsung RB34 с No Frost и инверторным компрессором. "
    "Доставка по Еревану и гарантия 2 года.",
    "meta_keywords_ru": "холодильник samsung, холодильник no frost, купить холодильник ереван",
    "meta_title_en": "Samsung RB34 refrigerator buy in Yerevan",
    "meta_description_en": "Samsung RB34 refrigerator with No Frost and inverter compressor. "
    "Delivery in Yerevan and 2-year warranty.",
    "meta_keywords_en": "samsung fridge, no frost refrigerator, buy fridge yerevan",
}


def rows_v1() -> list[dict[str, str]]:
    rows = [dict(GOOD)]
    rows.append(
        {
            **GOOD,
            "sku": "ZZ-1002",
            "brand": "LG",
            "meta_title_ru": "Стиральная машина LG F2V5 купить в Ереване",
            "meta_title_en": "Washing machine LG F2V5 buy in Yere",  # R05
            "meta_description_ru": "Стиральная машина LG F2V5 на 8 кг с паром и прямым "
            "приводом. Доставка по Еревану, гарантия.",
            "meta_description_en": "LG F2V5 washing machine, 8 kg, steam, direct drive. "
            "Delivery across Yerevan with warranty.",
            "meta_keywords_ru": "стиральная машина lg, , стиральная машина lg",  # R09
            "meta_keywords_en": "lg washer, washing machine yerevan",
        }
    )
    rows.append(
        {
            **GOOD,
            "sku": "ZZ-1003",
            "brand": "Bosch",
            "meta_title_ru": "Посудомоечная машина купить в Ереване",
            "meta_title_en": "Bosch SMS4 dishwasher buy in Yerevan",  # R06
            "meta_description_ru": "Посудомоечная машина на 13 комплектов, класс A++. "
            "Доставка по Еревану и официальная гарантия.",
            "meta_description_en": "Посудомоечная машина, 13 place settings",  # R07, R02
            "meta_keywords_ru": "посудомоечная машина",
            "meta_keywords_en": "dishwasher",
        }
    )
    rows.append(
        {
            **GOOD,
            "sku": "ZZ-1004",
            "brand": "Philips",
            "meta_title_ru": "Утюг",  # R01
            "meta_title_en": "",  # R03
            "meta_description_ru": "Паровой утюг Philips с керамической подошвой, "
            "мощность 2400 Вт. Доставка по Еревану.",
            "meta_description_en": "Philips steam iron with ceramic soleplate, 2400 W. "
            "Delivery in Yerevan...",  # R05
            "meta_keywords_ru": "утюг philips",
            "meta_keywords_en": "philips iron",
        }
    )
    rows.append({**GOOD, "sku": "ZZ-1005"})  # R04 c ZZ-1001
    return rows


def rows_v2() -> list[dict[str, str]]:
    rows = rows_v1()
    rows[1]["meta_title_en"] = "Washing machine LG F2V5 buy in Yerevan"  # R05 исправлено
    rows[2]["meta_description_en"] = (
        "Bosch dishwasher for 13 place settings, A++ class. "
        "Delivery in Yerevan and official warranty."
    )  # R07/R02
    rows[3]["meta_title_en"] = "Iron"  # R03 -> R01
    rows[4]["price"] = "1"  # R08
    return rows


def write(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "tests" / "data"
    out.mkdir(parents=True, exist_ok=True)
    write(out / "catalog_v1.csv", rows_v1())
    write(out / "catalog_v2.csv", rows_v2())
    print(f"written to {out}")
