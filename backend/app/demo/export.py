"""Write every scenario's documents + form JSON to a folder, for manual upload in the UI.

    python -m app.demo.export            # -> ../demo-documents/
    python -m app.demo.export some/dir
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from app.config import BACKEND_DIR
from app.demo.scenarios import SCENARIOS


def main(out_dir: str | None = None) -> None:
    root = Path(out_dir) if out_dir else BACKEND_DIR.parent / "demo-documents"
    for s in SCENARIOS:
        folder = root / s.key
        folder.mkdir(parents=True, exist_ok=True)
        for _slot, name, blob, _mime in s.build_files():
            (folder / name).write_bytes(blob)
        (folder / "form.json").write_text(json.dumps(s.form(), indent=2), encoding="utf-8")
        print(f"{s.key:24} expected {s.expected_status:9} -> {folder}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
