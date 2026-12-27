import json
import runpy
import tempfile
import unittest
from pathlib import Path

from test_assets import mod_fixture

from tools import catalog
from tools import publication as pub
from tools.assets import DLL_PATH


class IssueFormsTests(unittest.TestCase):
    def setUp(self):
        self.check_forms = runpy.run_path(".github/check-pages.py")["check_forms"]
        self.readme = Path("README.md").read_text(encoding="utf-8")
        self.contents = {
            str(path): path.read_text(encoding="utf-8")
            for path in Path(".github/ISSUE_TEMPLATE").glob("*.yml")
        }

    def test_registered_forms(self):
        self.check_forms(self.contents, self.readme, catalog.unique)

    def test_unicode_escapes_that_yaml_cannot_load(self):
        mod = ".github/ISSUE_TEMPLATE/mod.yml"
        for escape in (r"\ud800", r"\ud83d\ude00"):
            with (
                self.subTest(escape=escape),
                self.assertRaisesRegex(ValueError, "surrogate escapes"),
            ):
                data = self.contents[mod].replace("개인정보", "개인정보" + escape, 1)
                self.check_forms(
                    {**self.contents, mod: data}, self.readme, catalog.unique
                )

        data = self.contents[mod].replace("개인정보", r"개인정보 \\ud800 😀", 1)
        self.check_forms({**self.contents, mod: data}, self.readme, catalog.unique)

    def test_raw_characters_disallowed_or_folded_by_yaml(self):
        mod = ".github/ISSUE_TEMPLATE/mod.yml"
        for char in "\x7f\x84\x85\x86\x88\x9f\ufffe\uffff":
            with (
                self.subTest(char=ord(char)),
                self.assertRaisesRegex(ValueError, "Unsupported raw character"),
            ):
                data = self.contents[mod].replace("개인정보", "개인정보" + char, 1)
                self.check_forms(
                    {**self.contents, mod: data}, self.readme, catalog.unique
                )

        data = self.contents[mod].replace("개인정보", r"개인정보~\u0085\u00a0😀", 1)
        self.check_forms({**self.contents, mod: data}, self.readme, catalog.unique)

    def test_nonstandard_json_and_boolean_substitutions(self):
        config = ".github/ISSUE_TEMPLATE/config.yml"
        mod = ".github/ISSUE_TEMPLATE/mod.yml"
        for path, data, diagnostic in (
            (config, '{"blank_issues_enabled":0}', "Blank issues enabled"),
            (config, '{"blank_issues_enabled":"false"}', "Blank issues enabled"),
            (
                config,
                '{"blank_issues_enabled":false,"blank_issues_enabled":false}',
                "Duplicate JSON key",
            ),
            (config, '{"blank_issues_enabled":NaN}', "Invalid JSON number"),
            (config, '{"blank_issues_enabled":Infinity}', "Invalid JSON number"),
            (config, '{"blank_issues_enabled":-Infinity}', "Invalid JSON number"),
            (
                mod,
                self.contents[mod].replace('"required": true', '"required": 1', 1),
                "Invalid input: versions",
            ),
        ):
            with (
                self.subTest(path=path, diagnostic=diagnostic),
                self.assertRaisesRegex(ValueError, diagnostic),
            ):
                self.check_forms(
                    {**self.contents, path: data}, self.readme, catalog.unique
                )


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
        payload = {DLL_PATH: mod_fixture(phrase)}
        with self.assertRaisesRegex(ValueError, "Original English"):
            pub.check_originals(self.source, set(), payload)
        pub.check_originals(self.source, {phrase}, payload)
        with self.assertRaisesRegex(ValueError, "Original English"):
            pub.check_originals(
                self.source, {phrase}, {**payload, "guide": phrase.encode()}
            )

    def test_legitimate_korean_variants(self):
        for text in (
            "Steam UI 설정",
            "Ctrl Shift 키",
            "ㅋㅋㅋ",
            "사용량: {0} MB",
            "{0} / {1}",
            "{0}%",
            "10 mm",
            "…",
            "<color=#00ff00>정상</color>",
            "단축키 <b>Ctrl</b> Tab",
        ):
            with self.subTest(text=text):
                pub.check_text(text)

    def test_markup_and_hidden_characters(self):
        for text in (
            "<b>문</i>",
            "<i>문",
            "문\u200b",
            "문\ufeff",
            "문\x85",
            "문 <color=Source>내용</color>",
            "문 Ｏｐｅｎ",
            "문 AІ",
            "문\ud800",
        ):
            with self.subTest(text=repr(text)), self.assertRaises(ValueError):
                pub.check_text(text)

    def test_original_boundaries(self):
        for original, actual in (
            ("Go home", "Go home"),
            ("Wait!", "WAIT!"),
            ("Wait!", "메뉴 Wait!"),
            ("Wait!", "Notice: Wait!"),
            ("Open the gate", "OPEN  THE\nGATE"),
            ("Open the gate", "문 <b>Open</b> the gate!"),
            ("Open the gate", "메뉴 Open the gate에서"),
        ):
            self.row["source"] = original
            for member in (DLL_PATH, "guide"):
                payload = {DLL_PATH: mod_fixture()}
                payload[member] = (
                    mod_fixture(actual) if member == DLL_PATH else actual.encode()
                )
                with (
                    self.subTest(original=original, member=member),
                    self.assertRaisesRegex(ValueError, "Original English"),
                ):
                    pub.check_originals(self.source, set(), payload)

    def test_nonmatching_words_and_exact_matcher(self):
        payload = {
            DLL_PATH: mod_fixture("ReOpen the gates"),
            "guide": b"Open the gatehouse",
        }
        pub.check_originals(self.source, set(), payload)
        with self.assertRaisesRegex(ValueError, "Original English"):
            pub.check_originals(
                self.source,
                {"Open the gate"},
                {DLL_PATH: mod_fixture("Copy: Open the gate")},
            )

    def test_approved_tokens_cannot_reproduce_source(self):
        self.row["source"] = "Steam UI"
        self.entry = catalog.record(self.row, "메뉴 Steam UI", "draft")
        with self.assertRaisesRegex(ValueError, "Original"):
            pub.snapshot(self.source, {"Demo": {"key": self.entry}})

    def test_managed_heap_boundaries(self):
        for text in ("hello", "한" * 70):
            metadata = pub.managed_metadata(mod_fixture(text))
            self.assertEqual(list(pub.user_strings(metadata)), [text])
            with self.assertRaisesRegex(ValueError, "Invalid managed"):
                list(pub.user_strings(metadata[:33]))

    def test_staged_binding(self):
        data = catalog.read_json(Path("catalog/ko.json"))
        pub.check_bindings(data, catalog.read_json(Path("catalog/source.json")))
        row = next(iter(next(iter(data.values())).values()))
        row["text"] += " 번역 수정"
        pub.check_bindings(data, catalog.read_json(Path("catalog/source.json")))
        row["id"] += "0"
        with self.assertRaisesRegex(ValueError, "catalog identifiers"):
            pub.check_bindings(data, catalog.read_json(Path("catalog/source.json")))

    def test_runtime_keys_need_separate_review(self):
        data = catalog.read_json(Path("catalog/ko.json"))
        pub.check_runtime_keys(data)
        row = data["MainMenu"].pop("load_version")
        with self.assertRaisesRegex(ValueError, "PanelText dependency"):
            pub.check_runtime_keys(data)
        data["MainMenu"]["load_version"] = dict(row, text="버전 {1}")
        with self.assertRaisesRegex(ValueError, "PanelText dependency"):
            pub.check_runtime_keys(data)

    def test_new_source_labels_do_not_invalidate_existing_product_text(self):
        source = {
            "UI": {
                str(i): {"source": key}
                for i, key in enumerate(("Korean", "Menu", "Probably Stolen", "Info"))
            }
        }
        pub.check_originals(
            source,
            set(),
            {DLL_PATH: mod_fixture("Info"), "guide": b"Probably Stolen Korean menu"},
        )
        with self.assertRaisesRegex(ValueError, "Original English"):
            pub.check_originals(source, set(), {DLL_PATH: mod_fixture("Menu")})
        with self.assertRaisesRegex(ValueError, "Original English"):
            pub.check_originals(
                source,
                set(),
                {DLL_PATH: mod_fixture("Error"), "guide": b"Probably Stolen"},
            )
