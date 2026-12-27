import io
import json
import struct
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.catalog import load_catalog, matches, read_json, record, tables, valid
from tools.update import compare, merge, run, write


def row(i, source):
    return {"id": str(i), "source": source, "context": ["a" * 32, "", ""]}


class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "ko.json"
        self.old = {
            "UI": {
                "keep": row(1, "Open"),
                "cost": row(2, "Cost {0}"),
                "deleted": row(3, "Gone"),
                "backlog": row(4, "Old"),
            }
        }
        self.new = {
            "UI": {
                "keep": row(1, "Open"),
                "cost": row(2, "Cost {0}/{1}"),
                "added": row(5, "Sale"),
                "backlog": row(4, "Old"),
            }
        }
        self.catalog = {
            "UI": {
                key: record(self.old["UI"][key], text, status)
                for key, text, status in [
                    ("keep", "열기", "reviewed"),
                    ("cost", "비용 {0}", "reviewed"),
                    ("deleted", "삭제", "draft"),
                ]
            }
        }
        write(self.path, self.catalog)
        self.execute(self.old, "sync")

    def execute(self, snapshot, command, table=None):
        with (
            patch("tools.update.sources", return_value=snapshot),
            redirect_stdout(io.StringIO()),
        ):
            return run(command, self.root, self.root, self.path, table)

    def test_diff_only_pending_and_no_status_mutation(self):
        before = self.path.read_bytes()
        sheet = self.execute(self.new, "sync")
        work = read_json(sheet)
        self.assertEqual([r["key"] for r in work["rows"]], ["added", "cost"])
        changed = work["rows"][1]
        self.assertEqual(changed["previousSource"], "Cost {0}")
        self.assertTrue(changed["formatChanged"])
        self.assertEqual(changed["previous"]["status"], "reviewed")
        self.assertFalse(matches(self.new["UI"]["cost"], changed["previous"]))
        report = read_json(self.root / "report.json")
        self.assertEqual(report["removed"][0]["translation"]["text"], "삭제")
        self.assertEqual(
            report["progress"],
            {"reviewed": 1, "needs_review": 1, "untranslated": 2, "draft": 0},
        )
        self.assertEqual(before, self.path.read_bytes())
        with self.assertRaisesRegex(ValueError, "Pending translations"):
            self.execute(self.new, "accept")
        self.assertEqual(self.execute(self.new, "sync"), sheet)

    def test_partial_apply_preserves_unsent_edits_and_history(self):
        sheet = self.execute(self.new, "sync")
        work = read_json(sheet)
        added, changed = work["rows"]
        added.update(text="세일", action="draft")
        changed.update(text="미완성")
        write(sheet, work)
        original = sheet.read_bytes()
        self.execute(self.new, "sync")
        self.assertEqual(original, sheet.read_bytes())
        self.execute(self.new, "apply")
        self.assertEqual(read_json(sheet)["rows"], [changed])
        self.assertEqual(load_catalog(self.path)["UI"]["added"]["status"], "draft")
        self.assertEqual(
            read_json(next((self.root / "history").glob("*.json"))), self.catalog
        )
        changed.update(text="비용 {0}/{1}", action="reviewed")
        work["rows"] = [changed]
        write(sheet, work)
        self.execute(self.new, "apply")
        saved = load_catalog(self.path)
        self.assertEqual(
            saved["UI"]["cost"],
            record(self.new["UI"]["cost"], "비용 {0}/{1}", "reviewed"),
        )
        for key in ("keep", "deleted"):
            self.assertEqual(saved["UI"][key], self.catalog["UI"][key])
        self.execute(self.new, "accept")
        empty = self.execute(self.new, "sync")
        self.assertEqual(read_json(empty)["rows"], [])
        self.assertTrue(matches(self.old["UI"]["deleted"], saved["UI"]["deleted"]))

    def test_continuing_update_and_stale_sheet(self):
        sheet = self.execute(self.new, "sync")
        work = read_json(sheet)
        work["rows"][0].update(text="판매", action="reviewed")
        write(sheet, work)
        third = {"UI": {**self.new["UI"], "late": row(6, "Another")}}
        next_sheet = self.execute(third, "sync")
        self.assertNotEqual(sheet, next_sheet)
        self.assertEqual(len(read_json(next_sheet)["rows"]), 3)
        self.assertEqual(read_json(sheet), work)
        write(next_sheet, work)
        with self.assertRaisesRegex(ValueError, "Stale worksheet"):
            self.execute(third, "apply")
        self.assertEqual(load_catalog(self.path), self.catalog)

    def test_rename_and_reused_key(self):
        source = {
            "UI": {
                **self.old["UI"],
                "keep": row(21, "Open"),
                "renamed": row(2, "Cost {0}"),
            }
        }
        del source["UI"]["cost"]
        report, changes = compare(self.old, source, self.catalog)
        self.assertEqual(report["counts"]["removed"], 0)
        self.assertEqual([c["change"] for c in changes], ["replaced", "renamed"])
        self.assertEqual(changes[1]["renameSuggestion"]["status"], "reviewed")
        self.assertEqual(changes[1]["text"], "")

    def test_metadata_only_update_needs_review(self):
        edited = {**self.old["UI"]["keep"], "context": ["a" * 32, "", "01"]}
        changed = {"UI": {**self.old["UI"], "keep": edited}}
        report, rows = compare(self.old, changed, self.catalog)
        self.assertEqual(report["counts"]["changed"], 1)
        self.assertTrue(rows[0]["contextChanged"])
        self.assertEqual(report["progress"]["needs_review"], 1)
        self.assertFalse(matches(edited, self.catalog["UI"]["keep"]))

    def test_atomic_rejection_and_conflict(self):
        sheet = self.execute(self.new, "sync")
        work = read_json(sheet)
        added, changed = work["rows"]
        added.update(text="판매", action="draft")
        changed.update(text="비용 {1}", action="reviewed")
        write(sheet, work)
        with self.assertRaisesRegex(ValueError, "Invalid format.*UI/cost"):
            self.execute(self.new, "apply")
        self.assertEqual(load_catalog(self.path), self.catalog)
        changed.update(text="비용 {1}/{0}")
        write(sheet, work)
        self.catalog["UI"]["cost"]["text"] = "가격 {0}"
        write(self.path, self.catalog)
        with self.assertRaisesRegex(ValueError, "changed since export"):
            self.execute(self.new, "apply")
        self.assertEqual(load_catalog(self.path), self.catalog)
        self.execute(self.new, "refresh")
        self.assertEqual(
            read_json(next((self.root / "worksheets").glob("*.json"))), work
        )

    def test_table_review_and_replay(self):
        sheet = self.execute(self.old, "sync", "UI")
        work = read_json(sheet)
        item = next(r for r in work["rows"] if r["key"] == "deleted")
        item["action"] = "reviewed"
        write(sheet, work)
        self.execute(self.old, "apply", "UI")
        saved = load_catalog(self.path)
        self.assertEqual(saved["UI"]["deleted"]["status"], "reviewed")
        self.assertEqual(merge(saved, self.old, [item]), saved)
        with self.assertRaisesRegex(ValueError, "Duplicate edit"):
            merge(saved, self.old, [item, item])
        item["source"] = "wrong"
        with self.assertRaisesRegex(ValueError, "Stale source"):
            merge(saved, self.old, [item])

    def test_bad_status_and_corrupt_baseline(self):
        self.catalog["UI"]["cost"]["status"] = "approved"
        write(self.path, self.catalog)
        with self.assertRaisesRegex(ValueError, "Invalid record for UI/cost"):
            load_catalog(self.path)
        self.catalog["UI"]["cost"]["status"] = "draft"
        write(self.path, self.catalog)
        write(next((self.root / "snapshots").glob("*.json")), {})
        with self.assertRaisesRegex(ValueError, "Damaged baseline"):
            self.execute(self.new, "sync")

    def test_format_contract(self):
        source = "<b>{count}</b> {0:P0} {1} {1}"
        self.assertTrue(valid(source, "{1} <b>{count}</b> {1} {0:P0}"))
        for bad in ("{count}", "{1}", ":P0", "</b>"):
            self.assertFalse(valid(source, source.replace(bad, "", 1)))
        self.assertFalse(valid("{x:plural:one|many}", "{x:plural:one|many}"))

    def test_new_table_layout_and_locale_guard(self):
        def string(value):
            return struct.pack("<I", len(value)) + value + b"\0" * (-len(value) % 4)

        data = (
            string(b"UI2_en")
            + string(b"en")
            + bytes(16)
            + struct.pack("<Iq", 1, 19)
            + string(b"Example")
            + bytes(4)
            + b"/UI2_en.asset"
        )
        self.assertEqual(tables(data, "english"), {"UI2": {19: ("Example", "", "")}})
        with self.assertRaisesRegex(ValueError, "Wrong locale"):
            tables(data.replace(string(b"en"), string(b"ko")), "english")

    def test_updated_game_round_trip(self):
        from tools import publication as pub

        next_build = {
            "UI": {
                "menu-open.v2": row(1, "Open"),
                "cost": row(2, "<wave a=0.5>Cost {0:N0} / {1:F2}</wave>"),
                "backlog": row(40, "Replaced"),
            },
            "Trade.UI Hub-2": {
                "fee/rate": row(7, '<sprite name="coin" tint=1> {0:P1}'),
                "trade:weight": row(8, "{count} kg"),
            },
        }
        texts = {
            "menu-open.v2": "열기",
            "cost": "<wave a=0.5>{1:F2} 중 {0:N0} 사용</wave>",
            "backlog": "교체",
            "fee/rate": '<sprite name="coin" tint=1> {0:P1}',
            "trade:weight": "{count} kg",
        }
        sheet = self.execute(next_build, "sync")
        changes = read_json(sheet)
        report = read_json(self.root / "report.json")
        self.assertEqual(
            report["counts"],
            {
                "renamed": 1,
                "replaced": 1,
                "changed": 1,
                "added": 2,
                "removed": 1,
                "unchanged": 0,
                "pending": 5,
            },
        )
        for change in changes["rows"]:
            self.assertTrue(change["supported"])
            change.update(text=texts[change["key"]], action="draft")
        write(sheet, changes)
        self.execute(next_build, "apply")
        saved = load_catalog(self.path)
        active = {t: {k: saved[t][k] for k in rows} for t, rows in next_build.items()}
        with self.assertRaises(ValueError):
            pub.snapshot(next_build, saved)
        raw = pub.snapshot(next_build, active)
        projected = json.loads(raw)
        self.assertEqual(projected["UI"]["cost"]["text"], texts["cost"])
        pin = pub.binding_record(projected)
        pub.check_bindings(projected, pin)
        with self.assertRaisesRegex(ValueError, "catalog identifiers"):
            pub.check_bindings(projected, read_json(Path("catalog/source.json")))
        for bad in ("{0:N0}", "{1:F2} {0:P0}", "{1:F2} {0:N0} {0:N0}"):
            with self.subTest(text=bad), self.assertRaises(ValueError):
                pub.snapshot(
                    next_build,
                    {
                        **active,
                        "UI": {
                            **active["UI"],
                            "cost": dict(
                                active["UI"]["cost"], text=f"<wave a=0.5>{bad}</wave>"
                            ),
                        },
                    },
                )
        projected["UI"]["cost"]["text"] = texts["cost"].replace("F2", "F1")
        with self.assertRaisesRegex(ValueError, "format"):
            pub.check_bindings(projected, pin)

    def test_numeric_specifiers_are_preserved(self):
        for spec in ("N0", "P1", "F2", "D3", "0.00", "#,##0"):
            token = "{0:" + spec + "}"
            with self.subTest(spec=spec):
                self.assertTrue(valid("Amount " + token, token + "개"))
                self.assertFalse(valid("Amount " + token, "{0}개"))
        for unsupported in ("{0:plural:x}", "{0:unknown}", "{player}", "{0:F1234}"):
            self.assertFalse(valid(unsupported, unsupported))
