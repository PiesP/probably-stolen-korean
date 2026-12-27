import hashlib
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tools.package import payload, verify_build


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        tools = self.root / "tools"
        tools.mkdir()
        shutil.copyfile(
            Path(__file__).resolve().parents[1] / "tools/build.py", tools / "build.py"
        )
        (tools / "catalog.py").write_text(
            "from pathlib import Path\n"
            "import os, sys\n"
            "Path(sys.argv[2]).write_text(os.environ['BUILD_FIXTURE'], encoding='utf-8')\n",
            encoding="utf-8",
        )
        (tools / "smoke.py").write_text(
            "from pathlib import Path\n"
            "import sys\n"
            "Path(sys.argv[1], 'Catalog.cs').write_bytes(b'synthetic')\n",
            encoding="utf-8",
        )
        mod = self.root / "mod"
        mod.mkdir()
        (mod / "manifest.xml").write_text("manifest", encoding="utf-8")
        stubs = self.root / "stubs"
        stubs.mkdir()
        compiler = stubs / "dotnet"
        compiler.write_text(
            f"#!{sys.executable}\n"
            + textwrap.dedent(
                """\
                import os
                import sys
                import time
                from pathlib import Path

                name = os.environ["BUILD_FIXTURE"]
                if sys.argv[1] == "--list-sdks":
                    if name != "missing-sdk":
                        print("8.0.0 [/previous sdk]")
                        print("8.0.9 [/expected sdk]")
                    print("9.0.0 [/other sdk]")
                    if name == "listing-fails":
                        sys.exit(41)
                    sys.exit(0)

                catalog = Path(sys.argv[-2])
                dll = Path(sys.argv[-1].removeprefix("-out:"))
                assert catalog.parent == dll.parent
                stage = catalog.parent
                assert stage.parent == Path.cwd() / "dist"
                managed = Path(os.environ["GAME_DIR"]) / "Probably Stolen_Data/Managed"
                references = (
                    "mscorlib netstandard System System.Core Assembly-CSharp UnityEngine "
                    "UnityEngine.CoreModule Unity.ResourceManager Unity.Localization "
                    "UnityEngine.UI UnityEngine.UIModule Unity.TextMeshPro"
                ).split()
                assert sys.argv[1:] == [
                    "/expected sdk/8.0.9/Roslyn/bincore/csc.dll",
                    "-noconfig", "-nostdlib", "-nologo", "-target:library", "-langversion:9",
                    "-deterministic", "-optimize+", "-warnaserror+",
                    f"-pathmap:{stage}={Path.cwd() / '.local/cache'}",
                    *(f"-r:{managed}/{lib}.dll" for lib in references),
                    "src/ModEntry.cs", "src/Compatibility.cs", str(stage / "PanelText.cs"),
                    str(stage / "Catalog.cs"), f"-out:{stage}/ProbablyStolenKorean.dll",
                ]
                if name == "interrupted":
                    import signal
                    dll.write_bytes(b"unfinished")
                    os.kill(os.getppid(), signal.SIGTERM)
                    sys.exit(0)
                if name == "artifact-missing":
                    sys.exit(0)
                if name == "check":
                    assert catalog.read_bytes() == b"synthetic"
                if name == "first":
                    Path("first-ready").write_text("", encoding="utf-8")
                    limit = time.monotonic() + 10
                    while not Path("release-first").exists():
                        if time.monotonic() >= limit:
                            raise TimeoutError("first build was not released")
                        time.sleep(0.01)
                dll.write_bytes(catalog.read_bytes())
                if name == "fail":
                    sys.exit(23)
                """
            ),
            encoding="utf-8",
        )
        compiler.chmod(0o700)
        self.env = {
            **os.environ,
            "PATH": str(stubs),
            "GAME_DIR": str(self.root / "fixture game"),
        }
        self.out = self.root / "dist" / "ProbablyStolenKorean"
        self.dll = self.out / "ProbablyStolenKorean.dll"

    def build(self, name, *args):
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.build", *args],
            cwd=self.root,
            env={**self.env, "BUILD_FIXTURE": name},
            capture_output=True,
            check=False,
            timeout=15,
        )

    def assert_build(self, result, expected):
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(hashlib.sha256(expected).hexdigest().encode(), result.stdout)
        self.assertEqual(self.dll.read_bytes(), expected)

    def test_overlapping_builds_use_their_own_catalog_and_dll(self):
        build_output = self.out.relative_to(self.root)
        with ThreadPoolExecutor(max_workers=1) as executor:
            first = executor.submit(self.build, "first")
            try:
                limit = time.monotonic() + 10
                while not (self.root / "first-ready").exists():
                    if first.done():
                        self.fail(first.result().stderr.decode())
                    if time.monotonic() >= limit:
                        self.fail("first build did not reach compilation")
                    time.sleep(0.01)
                second = self.build("second")
                self.assert_build(second, b"second")
                verify_build(build_output, payload(self.out), second.stdout.decode())
            finally:
                (self.root / "release-first").touch()
            self.assert_build(first.result(), b"first")
        with self.assertRaisesRegex(ValueError, "Build output changed"):
            verify_build(build_output, payload(self.out), second.stdout.decode())
        self.assertEqual(
            list(self.out.parent.glob(".build.*")), [self.out.parent / ".build.lock"]
        )

    def test_termination_during_compile_discards_staging(self):
        self.assert_build(self.build("good"), b"good")
        result = self.build("interrupted")
        self.assertEqual(result.returncode, -signal.SIGTERM)
        self.assertEqual(self.dll.read_bytes(), b"good")
        self.assertEqual(
            list(self.out.parent.glob(".build.*")), [self.out.parent / ".build.lock"]
        )

    def test_compile_failure_preserves_the_previous_build(self):
        self.assert_build(self.build("good"), b"good")
        for case, status, message in (
            ("fail", 23, b""),
            ("missing-sdk", 1, b".NET SDK 8 required"),
            ("listing-fails", 41, b""),
            ("artifact-missing", 1, b"Compiler did not produce the mod assembly"),
        ):
            with self.subTest(case=case):
                result = self.build(case)
                self.assertEqual(result.returncode, status, result.stderr.decode())
                self.assertIn(message, result.stderr)
                self.assertEqual(result.stdout, b"")
                self.assertEqual(self.dll.read_bytes(), b"good")
                self.assertEqual((self.out / "manifest.xml").read_bytes(), b"manifest")
        self.assertEqual(
            list(self.out.parent.glob(".build.*")), [self.out.parent / ".build.lock"]
        )

    def test_check_is_disposable_and_usage_errors_exit_before_staging(self):
        self.assert_build(self.build("good"), b"good")
        before = [path.read_bytes() for path in sorted(self.out.iterdir())]
        result = self.build("check", "--check")
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(b"Runtime compiled with synthetic inputs.", result.stdout)
        self.assertEqual(
            [path.read_bytes() for path in sorted(self.out.iterdir())], before
        )
        self.assertEqual(
            list(self.out.parent.glob(".build.*")), [self.out.parent / ".build.lock"]
        )
        for args in (("bad-flag",), ("--check", "extra")):
            with self.subTest(args=args):
                result = self.build("check", *args)
                self.assertEqual(result.returncode, 2, result.stderr.decode())
                self.assertIn(
                    b"Usage: python3 -B -m tools.build [--check]", result.stderr
                )
