"""Выгружает контракт в api/openapi.json. В CI с --check падает, если контракт устарел.

python scripts/export_openapi.py          # обновить файл
python scripts/export_openapi.py --check  # проверить, что файл соответствует коду
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from metacheck.api.main import create_app  # noqa: E402
from metacheck.config import Settings  # noqa: E402

TARGET = ROOT / "api" / "openapi.json"


def render() -> str:
    app = create_app(Settings(database_url="postgresql+psycopg://u:p@localhost/x"))
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    spec = render()
    if "--check" in sys.argv:
        if not TARGET.exists() or TARGET.read_text(encoding="utf-8") != spec:
            print("api/openapi.json устарел: запустите python scripts/export_openapi.py")
            sys.exit(1)
        print("api/openapi.json актуален")
    else:
        TARGET.write_text(spec, encoding="utf-8")
        print(f"written {TARGET.relative_to(ROOT)}")
