"""Compile the runtime with installed managed assemblies or publish a local build."""

import fcntl
import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_GAME = "/mnt/c/Program Files (x86)/Steam/steamapps/common/Probably Stolen"
REFERENCES = (
    "mscorlib",
    "netstandard",
    "System",
    "System.Core",
    "Assembly-CSharp",
    "UnityEngine",
    "UnityEngine.CoreModule",
    "Unity.ResourceManager",
    "Unity.Localization",
    "UnityEngine.UI",
    "UnityEngine.UIModule",
    "Unity.TextMeshPro",
)
DLL = "ProbablyStolenKorean.dll"
OUTPUT_FILES = ("manifest.xml", DLL)


def sdk_compiler():
    listing = subprocess.check_output(["dotnet", "--list-sdks"], text=True)
    for line in reversed(listing.splitlines()):
        sdk = re.fullmatch(r"(8\.\S+)\s+\[(.+)\]", line)
        if sdk:
            version, directory = sdk.groups()
            return Path(directory) / version / "Roslyn/bincore/csc.dll"
    raise ValueError(".NET SDK 8 required")


def publish(stage, dist):
    shutil.copyfile("mod/manifest.xml", stage / "manifest.xml")
    output = dist / "ProbablyStolenKorean"
    # Keep publication and checksum readback together even across processes.
    with (dist / ".build.lock").open("wb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        output.mkdir(exist_ok=True)
        for name in OUTPUT_FILES:
            (stage / name).replace(output / name)
        for name in OUTPUT_FILES:
            path = output / name
            with path.open("rb") as file:
                checksum = hashlib.file_digest(file, "sha256").hexdigest()
            print(f"{checksum}  {path}")


def build(check):
    game_data = (
        Path(os.environ.get("GAME_DIR") or DEFAULT_GAME) / "Probably Stolen_Data"
    )
    managed = game_data / "Managed"
    dist = Path("dist")
    dist.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".build.", dir=Path.cwd() / dist
    ) as directory:
        stage = Path(directory)
        if check:
            generate = ["-m", "tools.smoke", stage]
        else:
            generate = [
                "tools/catalog.py",
                game_data / "StreamingAssets/aa/StandaloneWindows64",
                stage / "Catalog.cs",
            ]
        subprocess.run([sys.executable, "-B", *generate], check=True)
        subprocess.run(
            [
                "dotnet",
                sdk_compiler(),
                "-noconfig",
                "-nostdlib",
                "-nologo",
                "-target:library",
                "-langversion:9",
                "-deterministic",
                "-optimize+",
                "-warnaserror+",
                f"-pathmap:{stage}={Path.cwd() / '.local/cache'}",
                *(f"-r:{managed / (lib + '.dll')}" for lib in REFERENCES),
                "src/ModEntry.cs",
                "src/Compatibility.cs",
                stage / "PanelText.cs",
                stage / "Catalog.cs",
                f"-out:{stage / DLL}",
            ],
            check=True,
        )
        if not (stage / DLL).is_file():
            raise ValueError("Compiler did not produce the mod assembly")
        if check:
            print(
                "Runtime compiled with synthetic inputs. No mod installed or published."
            )
        else:
            publish(stage, dist)


def main(args):
    if args not in ([], ["--check"]):
        print("Usage: python3 -B -m tools.build [--check]", file=sys.stderr)
        return 2
    os.chdir(Path(__file__).resolve().parents[1])
    try:
        build(bool(args))
    except subprocess.CalledProcessError as error:
        return error.returncode if error.returncode > 0 else 128 - error.returncode
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return (
            127
            if isinstance(error, FileNotFoundError) and error.filename == "dotnet"
            else 1
        )
    return 0


def run_cli(action):
    # Unwind TemporaryDirectory and subprocess.run before reporting the signal.
    class Terminated(BaseException):
        pass

    def stop(number, _frame):
        raise Terminated(number)

    signal.signal(signal.SIGHUP, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        return action()
    except Terminated as error:
        number = error.args[0]
        signal.signal(number, signal.SIG_DFL)
        signal.raise_signal(number)


if __name__ == "__main__":
    raise SystemExit(run_cli(lambda: main(sys.argv[1:])))
