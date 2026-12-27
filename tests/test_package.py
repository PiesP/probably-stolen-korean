import io
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from tools.catalog import record
from tools.package import (
    DLL,
    MOD,
    archive,
    check_coverage,
    payload,
    release_identity,
    save,
    verify,
)


class PackageTests(unittest.TestCase):
    def test_default_game_path_is_available_to_maintenance_commands(self):
        from tools import build, package

        self.assertEqual(package.DEFAULT, build.DEFAULT_GAME)
        self.assertTrue(Path(package.DEFAULT).is_absolute())

    def fixture(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root / DLL).write_bytes(b"synthetic")
        (root / "manifest.xml").write_bytes(Path("mod/manifest.xml").read_bytes())
        return payload(root)

    def test_coverage(self):
        row = {"source": "Play", "id": "1", "context": []}
        item = record(row, "시작", "draft")
        source = {"UI": {"play": row}}
        self.assertEqual(check_coverage(source, {"UI": {"play": item}}), {"draft": 1})
        reviewed = record(row, "시작", "reviewed")
        self.assertEqual(
            check_coverage(source, {"UI": {"play": reviewed}}), {"reviewed": 1}
        )
        for bad, message in (
            ({}, "table set differs"),
            ({"UI": {"quit": item}}, "key set differs in UI"),
            ({"UI": {"play": dict(item, id="2")}}, "Stale translation UI/play"),
            (
                {"UI": {"play": dict(item, sourceHash="0" * 64)}},
                "Stale translation UI/play",
            ),
        ):
            with (
                self.subTest(message=message),
                self.assertRaisesRegex(ValueError, message),
            ):
                check_coverage(source, bad)

    def test_stable_identity(self):
        files = self.fixture()
        channel, name = release_identity(files)
        self.assertRegex(channel, r"^v[0-9]+[.][0-9]+[.][0-9]+$")
        self.assertEqual(name, f"{MOD}-{channel}.zip")
        key = f"{MOD}/manifest.xml"
        manifest = ET.fromstring(files[key])
        manifest.find("ModVersion").text = channel[1:] + "-preview"
        with self.assertRaisesRegex(ValueError, "Invalid release version"):
            release_identity({**files, key: ET.tostring(manifest)})

    def test_release_contents(self):
        files = self.fixture()
        self.assertEqual(
            set(files), {f"{MOD}/{DLL}", f"{MOD}/manifest.xml", "README.ko.txt"}
        )
        manifest = ET.fromstring(files[f"{MOD}/manifest.xml"])
        self.assertEqual(manifest.findtext("ID"), "piesp_probably_stolen_korean")
        self.assertEqual(
            [a.text for a in manifest.findall("Assemblies/Assembly")], [DLL]
        )
        self.assertIn("AI", files["README.ko.txt"].decode())
        data = archive(files)
        verify(data, files)
        self.assertEqual(data, archive(dict(reversed(list(files.items())))))
        with self.assertRaisesRegex(ValueError, "Unexpected archive entries"):
            verify(archive({**files, ".local/log": b"private"}), files)
        with self.assertRaisesRegex(ValueError, "Archive mismatch for .*dll"):
            verify(archive({**files, f"{MOD}/{DLL}": b"changed"}), files)

    def test_extra_files_and_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in (DLL, "manifest.xml", "unwanted.pdb"):
                (root / name).write_bytes(b"test")
            with self.assertRaisesRegex(ValueError, "Unexpected mod folder contents"):
                payload(root)
            target = root / "preview"
            save(target, {"a.zip": b"original"})
            save(target, {"a.zip": b"original"})
            with self.assertRaisesRegex(ValueError, "Refusing to replace"):
                save(target, {"a.zip": b"new"})
            self.assertEqual((target / "a.zip").read_bytes(), b"original")

    def test_unlisted_archive_data(self):
        files = self.fixture()
        raw = archive(files)
        wrapped = io.BytesIO(raw)
        with zipfile.ZipFile(wrapped, "a") as package:
            package.comment = b"UnityFS\x00hidden"
        for data in (raw + b"extra", b"extra" + raw, wrapped.getvalue()):
            with (
                self.subTest(size=len(data)),
                self.assertRaisesRegex(ValueError, "archive data"),
            ):
                verify(data, files)
