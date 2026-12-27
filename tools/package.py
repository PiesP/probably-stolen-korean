"""Build the stable GitHub candidate from a clean checkout and the tested Steam game."""

import hashlib
import io
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

from tools import publication
from tools.assets import check_archive, check_assets
from tools.build import DEFAULT_GAME
from tools.catalog import inputs, load_catalog, matches, read_json, sources

MOD = "ProbablyStolenKorean"
DLL = MOD + ".dll"
BUILD = "27617545"
ASSEMBLY = "ef911b18e4a8e918078a73750544035380c96faf4bac3d828c209fccc89cde59"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_coverage(source, catalog):
    if source.keys() != catalog.keys():
        raise ValueError("Translation table set differs")
    counts = Counter()
    for table, entries in source.items():
        if entries.keys() != catalog[table].keys():
            raise ValueError(f"Translation key set differs in {table}")
        for key, row in entries.items():
            entry = catalog[table][key]
            if not matches(row, entry):
                raise ValueError(f"Stale translation {table}/{key}")
            counts[entry["status"]] += 1
    return counts


def check_game(game):
    steam = (game.parent.parent / "appmanifest_4348910.acf").read_text(encoding="utf-8")
    if re.findall(r'^\s*"buildid"\s+"(\d+)"', steam, re.MULTILINE) != [BUILD]:
        raise ValueError("Unexpected Steam build")
    data = game / "Probably Stolen_Data"
    if digest((data / "Managed/Assembly-CSharp.dll").read_bytes()) != ASSEMBLY:
        raise ValueError("Unexpected game assembly")
    source = sources(data / "StreamingAssets/aa/StandaloneWindows64")
    entries = load_catalog(inputs() / "ko.json")
    counts = check_coverage(source, entries)
    export = publication.snapshot(source, entries)
    publication.check_snapshot(Path("."), export)
    publication.check_bindings(entries, read_json(Path("catalog/source.json")))
    publication.check_runtime_keys(entries)
    matchers = publication.check_panel(read_json(inputs() / "panel.json"))
    print(f"Steam {BUILD}, Assembly-CSharp {ASSEMBLY}, {dict(counts)}", flush=True)
    return source, matchers


def payload(root):
    if root.is_symlink() or {p.name for p in root.iterdir()} != {DLL, "manifest.xml"}:
        raise ValueError("Unexpected mod folder contents")
    files = {}
    for path in (root / DLL, root / "manifest.xml", Path("docs/README.ko.txt")):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected regular file {path}")
        files[f"{MOD}/{path.name}" if path.parent == root else path.name] = (
            path.read_bytes()
        )
    return files


def verify_build(root, files, build_log):
    expected = [
        f"{digest(files[f'{MOD}/{name}'])}  {root / name}"
        for name in ("manifest.xml", DLL)
    ]
    if build_log.splitlines()[-2:] != expected:
        raise ValueError("Build output changed before packaging")


def archive(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as out:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            out.writestr(
                info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
            )
    return stream.getvalue()


def verify(data, files):
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        if sorted(package.namelist()) != sorted(files):
            raise ValueError("Unexpected archive entries")
        check_archive(package, len(data))
        for name, expected in files.items():
            if package.read(name) != expected:
                raise ValueError(f"Archive mismatch for {name}")


def save(folder, assets):
    if folder.exists():
        if folder.is_symlink() or {p.name for p in folder.iterdir()} != assets.keys():
            raise ValueError(f"Unexpected existing release contents in {folder}")
        for name, data in assets.items():
            path = folder / name
            if path.is_symlink() or not path.is_file() or path.read_bytes() != data:
                raise ValueError(f"Refusing to replace {path}")
        return
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp) / folder.name
        stage.mkdir()
        for name, data in assets.items():
            (stage / name).write_bytes(data)
        stage.rename(folder)


def revision():
    if subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=all"]
    ):
        raise ValueError("Commit or isolate changes before packaging")
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def release_identity(files):
    manifest = ET.fromstring(files[f"{MOD}/manifest.xml"])
    if manifest.findtext("Name") != "Probably Stolen Korean (PiesP)":
        raise ValueError("Unexpected release display name")
    version = manifest.findtext("ModVersion", "")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Invalid release version")
    channel = f"v{version}"
    name = f"{MOD}-{channel}.zip"
    sizes = read_json(Path("catalog/source.json"))["tables"]
    # Match complete counts without making release wording part of the API.
    count = sum(sizes.values())
    entries = re.compile(rf"(?<![0-9,])(?:{count:,}|{count})(?![0-9,])")
    if not entries.search(manifest.findtext("Description", "")):
        raise ValueError("Update release coverage in the manifest")
    for path in ("docs/README.ko.txt", "docs/github-release.ko.md"):
        text = Path(path).read_text(encoding="utf-8")
        if not (
            all(token in text for token in (name, BUILD, "AI"))
            and entries.search(text)
            and re.search(rf"(?<![0-9,]){len(sizes)}(?![0-9,])", text)
        ):
            raise ValueError(f"Update release information in {path}")
    return channel, name


def main():
    head = revision()
    inputs_before = {
        name: (inputs() / name).read_bytes() for name in ("ko.json", "panel.json")
    }
    source, matchers = check_game(
        Path(os.environ.get("GAME_DIR") or DEFAULT_GAME).resolve()
    )
    build = subprocess.run(
        [sys.executable, "-B", "-m", "tools.build"],
        check=False,
        stdout=subprocess.PIPE,
        encoding="utf-8",
    )
    print(build.stdout, end="", flush=True)
    build.check_returncode()
    subprocess.run(
        ["python3", "-B", "-m", "unittest", "discover", "-s", "tests", "-v"], check=True
    )
    root = Path("dist") / MOD
    files = payload(root)
    if any(
        (inputs() / name).read_bytes() != raw for name, raw in inputs_before.items()
    ):
        raise ValueError("Translation inputs changed during build")
    verify_build(root, files, build.stdout)
    check_assets(files)
    publication.check_originals(source, matchers, files)
    channel, name = release_identity(files)
    data = archive(files)
    verify(data, files)
    checksum = f"{digest(data)}  {name}\n"
    if head != revision():
        raise ValueError("Source revision changed while packaging")
    folder = Path("dist/releases") / channel
    save(folder, {name: data, "SHA256SUMS.txt": checksum.encode("ascii")})
    print(f"{head} {folder} {len(data)} bytes")
    print(checksum, end="")
    for path, content in files.items():
        print(digest(content), path)


if __name__ == "__main__":
    main()
