"""Verify the public release without installing the game or loading the DLL."""

import hashlib
import io
import os
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

BASE = "https://github.com/PiesP/probably-stolen-korean/releases"
TAG = "v0.8.7"
SHA256 = "ba61cab1c5a6a9d9b5b82e8afdb72ceb30e3ee92f3038ab85a70fb39c427da4d"
MOD = "ProbablyStolenKorean"
GAME_VERSION = "1.0.2.2"
# During rollout only, replace LIVE with the previous published tuple.
LIVE = (
    "v0.8.6",
    "ae6cb8e52f504138e19021bce300118cd57f4e7cc1d80b34479cfe8d409ed705",
    "1.0.2.2",
)


def download(name):
    with urllib.request.urlopen(
        f"{BASE}/download/{TAG}/{name}", timeout=30
    ) as response:
        return response.read(4 * 1024 * 1024)


def verify(data, sums):
    name = f"{MOD}-{TAG}.zip"
    if (
        sums != f"{SHA256}  {name}\n".encode()
        or hashlib.sha256(data).hexdigest() != SHA256
    ):
        raise ValueError("Release checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        expected = [f"{MOD}/{MOD}.dll", f"{MOD}/manifest.xml", "README.ko.txt"]
        if sorted(package.namelist()) != sorted(expected) or package.testzip():
            raise ValueError("Unexpected archive contents")
        root = ET.fromstring(package.read(expected[1]))
        if (
            root.findtext("ID") != "piesp_probably_stolen_korean"
            or root.findtext("ModVersion") != TAG[1:]
            or root.findtext("GameVersions/Version") != GAME_VERSION
            or root.findtext("Assemblies/Assembly") != f"{MOD}.dll"
            or root.findall("Capabilities/*")
            or root.findall("Prerequisites/*")
        ):
            raise ValueError("Manifest contract changed")
        guide = package.read("README.ko.txt").decode()
        if name not in guide or "AI" not in guide:
            raise ValueError("Missing installation details")


if __name__ == "__main__":
    if f"]({BASE}/tag/{LIVE[0]})" not in Path("README.md").read_text():
        raise SystemExit("README release link mismatch")
    if os.getenv("GITHUB_EVENT_NAME") == "release":
        if os.getenv("GITHUB_REF_NAME") != TAG:
            raise SystemExit("Review the new release pin")
    else:
        TAG, SHA256, GAME_VERSION = LIVE
    verify(download(f"{MOD}-{TAG}.zip"), download("SHA256SUMS.txt"))
    print(f"Verified {TAG} SHA-256 {SHA256}")
