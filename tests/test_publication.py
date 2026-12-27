import json
import tempfile
import unittest
from pathlib import Path

from tools import catalog
from tools import publication as pub
from tools.assets import DLL_PATH


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.row = {"id": "9007199254740993", "source": "Open the gate", "context": []}
        self.source = {"Demo": {"key": self.row}}
        self.entry = catalog.record(self.row, "문을 여세요.\r\n다음", "draft")
        self.entries = {"Demo": {"key": self.entry}}

    def test_projection(self):
        raw = pub.snapshot(self.source, self.entries)
        record = json.loads(raw)["Demo"]["key"]
        self.assertEqual(
            record, {k: self.entry[k] for k in ("id", "text", "sourceHash")}
        )
        self.entry["status"] = "reviewed"
        self.assertEqual(pub.snapshot(self.source, self.entries), raw)
        self.entry["text"] = "문을 열어요."
        self.assertNotEqual(pub.snapshot(self.source, self.entries), raw)

    def test_source_and_embedded_data(self):
        for text in (
            "Open the gate",
            "OPEN THE GATE",
            "문 Open the gate",
            "문\x00",
            "문 UnityFS",
            "문 " + "1" * 64,
            "<b>문</b>",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.entry["text"] = text
                pub.snapshot(self.source, self.entries)
        for text in ("...", "10mm", "{0} kcal", "Steam 설정"):
            pub.check_text(text)
        with self.assertRaisesRegex(ValueError, "markup arguments"):
            pub.check_text("<color=Original>문</color>")
        with self.assertRaisesRegex(ValueError, "UI matchers"):
            pub.check_panel({"synthetic": "Open the gate"})

    def test_staged_schema(self):
        row = json.loads(pub.snapshot(self.source, self.entries))["Demo"]["key"]
        for values in (
            {"source": "sample"},
            {"status": "draft"},
            {"id": 123},
            {"sourceHash": "abc"},
            {"text": "English"},
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                pub.validate({"Demo": {"key": {**row, **values}}})
        with self.assertRaises(ValueError):
            pub.validate({"Demo": {"Not an identifier": row}})

    def test_binding(self):
        for field in ("id", "sourceHash"):
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(ValueError, "source binding"),
            ):
                pub.snapshot(
                    self.source, {"Demo": {"key": dict(self.entry, **{field: "2"})}}
                )
        with self.assertRaisesRegex(ValueError, "key set"):
            pub.snapshot(self.source, {"Demo": {}})

    def test_version_and_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "mod").mkdir()
            (root / "catalog").mkdir()
            manifest = root / "mod/manifest.xml"
            manifest.write_bytes(b"<M><ModVersion>1.2.3</ModVersion></M>")
            raw = pub.snapshot(self.source, self.entries)
            for name, data in pub.files(raw, manifest.read_bytes()).items():
                (root / name).write_bytes(data)
            pub.check_snapshot(root, raw)
            with self.assertRaisesRegex(ValueError, "Stale"):
                pub.check_snapshot(root, raw + b" ")
            manifest.write_bytes(manifest.read_bytes().replace(b"1.2.3", b"1.2.4"))
            with self.assertRaisesRegex(ValueError, "Stale"):
                pub.check_snapshot(root, raw)

    def test_original_in_release(self):
        phrase = self.row["source"]
        payload = {DLL_PATH: phrase.encode("utf-16le")}
        with self.assertRaisesRegex(ValueError, "Original English"):
            pub.check_originals(self.source, set(), payload)
        pub.check_originals(self.source, {phrase}, payload)
        with self.assertRaisesRegex(ValueError, "Original English"):
            pub.check_originals(
                self.source, {phrase}, {**payload, "guide": phrase.encode()}
            )
