import hashlib
import os
import shutil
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
            Path(__file__).resolve().parents[1] / "tools/build.sh", tools / "build.sh"
        )
        (tools / "catalog.py").write_text(
            "from pathlib import Path\n"
            "import os, sys\n"
            "Path(sys.argv[2]).write_text(os.environ['BUILD_FIXTURE'], encoding='utf-8')\n",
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

                if sys.argv[1] == "--list-sdks":
                    print("8.0.0 [/sdk]")
                    sys.exit(0)

                name = os.environ["BUILD_FIXTURE"]
                catalog = Path(sys.argv[-2])
                dll = Path(sys.argv[-1].removeprefix("-out:"))
                assert catalog.parent == dll.parent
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
            "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}",
            "GAME_DIR": str(self.root / "fixture game"),
        }
        self.out = self.root / "dist" / "ProbablyStolenKorean"
        self.dll = self.out / "ProbablyStolenKorean.dll"

    def build(self, name):
        return subprocess.run(
            ["bash", "tools/build.sh"],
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

    def test_compile_failure_preserves_the_previous_build(self):
        self.assert_build(self.build("good"), b"good")
        result = self.build("fail")
        self.assertEqual(result.returncode, 23, result.stderr.decode())
        self.assertEqual(self.dll.read_bytes(), b"good")
        self.assertEqual((self.out / "manifest.xml").read_bytes(), b"manifest")
        self.assertEqual(
            list(self.out.parent.glob(".build.*")), [self.out.parent / ".build.lock"]
        )
