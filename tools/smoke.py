"""Produce disposable compiler inputs without accessing any private text."""

import sys
from pathlib import Path

from .catalog import emit, record, render_panel


def generate(stage):
    row = {"id": "1", "source": "<b>{0}</b>", "context": []}
    entry = record(row, "<b>sample {0}</b>", "draft")
    emit({"Example": {"demo": row}}, {"Example": {"demo": entry}}, stage / "Catalog.cs")
    labels = {f"label{i}": f"sample-{i}" for i in range(20)}
    template = Path("src/PanelText.cs").read_text()
    (stage / "PanelText.cs").write_text(render_panel(template, labels))


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
