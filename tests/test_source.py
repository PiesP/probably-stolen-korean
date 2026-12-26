import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.catalog import read_json, render_panel
from tools.smoke import generate


class SourceTests(unittest.TestCase):
    def test_synthetic_generation(self):
        with tempfile.TemporaryDirectory() as root:
            stage = Path(root)
            generate(stage)
            self.assertIn("sample {0}", (stage / "Catalog.cs").read_text())
            self.assertNotIn("@label", (stage / "PanelText.cs").read_text())

    def test_panel_literal_and_shape(self):
        slot = "label0"
        self.assertEqual(render_panel('"@label0"', {slot: 'a"b\n'}), '"a\\"b\\n"')
        for labels in ({}, {slot: " "}, {slot: "x", "extra": "y"}):
            with self.assertRaisesRegex(ValueError, "Invalid panel"):
                render_panel('"@label0"', labels)

    def test_missing_inputs_do_not_publish(self):
        with tempfile.TemporaryDirectory() as root:
            stage = Path(root)
            result = subprocess.run(
                ["python3", "tools/catalog.py", root, str(stage / "Catalog.cs")],
                env={**os.environ, "PSK_INPUTS": root},
                capture_output=True,
                check=False,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Missing private inputs", result.stderr)
            self.assertEqual(list(stage.iterdir()), [])

    def test_duplicate_key(self):
        with tempfile.TemporaryDirectory() as root:
            file = Path(root) / "example.json"
            file.write_text('{"key":1,"key":2}')
            with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
                read_json(file)
