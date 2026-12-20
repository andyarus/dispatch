"""Run from the repository root with python -m backend.export."""
import json
from pathlib import Path

from backend.domain import ADVICE, generate


def export(directory: Path) -> None:
    rows = generate()
    history = {row["id"]: row.pop("history") for row in rows}
    directory.mkdir(parents=True, exist_ok=True)
    for name, data in (("demo", {"rows": rows, "advice": ADVICE}), ("history", history)):
        (directory / f"{name}.json").write_text(
            json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )


if __name__ == "__main__":
    export(Path(__file__).resolve().parents[1] / "web" / "public")
