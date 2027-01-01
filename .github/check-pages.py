"""Verify the staged public tree, catalog, screenshots, and issue forms."""

import hashlib
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

EXPECTED = (
    ".github/ISSUE_TEMPLATE/config.yml",
    ".github/ISSUE_TEMPLATE/feature_request.yml",
    ".github/ISSUE_TEMPLATE/mod.yml",
    ".github/ISSUE_TEMPLATE/translation.yml",
    ".github/check-pages.py",
    ".github/check-release.py",
    ".github/workflows/codeql.yml",
    ".github/workflows/distribution.yml",
    ".gitignore",
    "CONTRIBUTING.md",
    "LICENSE",
    "NOTICE.md",
    "README.md",
    "catalog/ko.json",
    "catalog/ko.sha256",
    "catalog/source.json",
    "docs/README.ko.txt",
    "docs/github-release.ko.md",
    "mod/manifest.xml",
    "screenshots/01-news.jpg",
    "screenshots/02-trade.jpg",
    "src/Compatibility.cs",
    "src/ModEntry.cs",
    "src/PanelText.cs",
    "tests/CompatibilityTests.cs",
    "tests/test_assets.py",
    "tests/test_build.py",
    "tests/test_package.py",
    "tests/test_publication.py",
    "tests/test_source.py",
    "tests/test_update.py",
    "tools/assets.py",
    "tools/build.py",
    "tools/catalog.py",
    "tools/package.py",
    "tools/publication.py",
    "tools/smoke.py",
    "tools/update.py",
)
SCREENSHOTS = {
    "screenshots/01-news.jpg": "1cacc8c33c212072a2af27d146c43b0695182ee387522a2500df0061bcebf5f9",
    "screenshots/02-trade.jpg": "daabc4b8fc1aec83d8d1adc2be9f487ba73b6ef6ea258d1bb2eea4944e55781b",
}
PRIVATE = re.compile(
    r'"sourceHash"\s*:\s*"[0-9a-f]{64}"|"label[0-9]+"\s*:\s*"'
    r"|^internal static class Catalog\s*\{",
    re.ASCII | re.MULTILINE,
)
HANGUL = re.compile("[가-힣]")
# YAML rejects escaped surrogate code units, even in JSON surrogate pairs.
JSON_ESCAPE = re.compile(r"\\\\|\\u[dD][89a-fA-F][0-9a-fA-F]{2}")


def git(*args):
    try:
        return subprocess.check_output(["git", *args])
    except subprocess.CalledProcessError as error:
        raise ValueError("Unable to inspect index") from error


def check_tree():
    entries = [
        entry.split(b"\t", 1)
        for entry in git("ls-files", "--stage", "-z").split(b"\0")
        if entry
    ]
    if sorted(name for _, name in entries) != sorted(
        name.encode() for name in EXPECTED
    ):
        raise ValueError("Unexpected distribution tree")

    contents = {}
    for metadata, name in entries:
        name = name.decode("ascii")
        path = Path(name)
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Invalid file: {name}")
        mode, blob, stage = metadata.split()
        if mode not in (b"100644", b"100755") or stage != b"0":
            raise ValueError(f"Unexpected mode at {name}")
        raw = git("cat-file", "blob", blob.decode("ascii"))
        if path.read_bytes() != raw:
            raise ValueError(f"Unstaged changes at {name}")
        if name in SCREENSHOTS:
            if hashlib.sha256(raw).hexdigest() != SCREENSHOTS[name]:
                raise ValueError(f"Review changed screenshot at {name}")
            contents[name] = raw
            continue
        if name == "catalog/ko.json":
            continue
        if (
            len(raw) > 65536
            or b"\0" in raw
            or raw.startswith((b"MZ", b"UnityFS", b"PK\x03\x04"))
        ):
            raise ValueError(f"Invalid public text at {name}")
        try:
            data = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError(f"Invalid public text at {name}") from error
        if PRIVATE.search(data) or (name == "src/PanelText.cs" and HANGUL.search(data)):
            raise ValueError(f"Private data at {name}")
        contents[name] = data
    return contents


def invalid_number(token):
    raise ValueError(f"Invalid JSON number {token}")


def check_forms(contents, readme, unique):
    def issue_form(key):
        path = f".github/ISSUE_TEMPLATE/{key}.yml"
        text = contents[path]
        # YAML rejects these controls or folds a literal next-line character.
        if re.search(r"[\x7f-\x9f\ufffe\uffff]", text):
            raise ValueError(f"Unsupported raw character in issue form at {path}")
        try:
            if any(
                escape[0].startswith("\\u") for escape in JSON_ESCAPE.finditer(text)
            ):
                raise ValueError(
                    "Write Unicode characters directly instead of using surrogate escapes"
                )
            return json.loads(
                text, object_pairs_hook=unique, parse_constant=invalid_number
            )
        except ValueError as error:
            raise ValueError(f"Invalid issue form at {path}: {error}") from error

    config = issue_form("config")
    if (
        not isinstance(config, dict)
        or config.keys() != {"blank_issues_enabled"}
        or config["blank_issues_enabled"] is not False
    ):
        raise ValueError("Blank issues enabled")

    for key, ids in (
        ("mod", ["symptom", "steps", "mods"]),
        ("translation", ["scene", "text", "suggestion"]),
        ("feature_request", ["problem", "expected", "alternatives"]),
    ):
        url = f"https://github.com/PiesP/probably-stolen-korean/issues/new?template={key}.yml"
        if f"]({url})" not in readme:
            raise ValueError(f"Missing link: {key}")
        form = issue_form(key)
        fields = form.get("body") if isinstance(form, dict) else None
        if not isinstance(fields, list) or not all(
            isinstance(field, dict) for field in fields
        ):
            raise ValueError(f"Unexpected fields: {key}")
        try:
            notice = fields[0]["attributes"]["value"]
        except (IndexError, KeyError, TypeError) as error:
            raise ValueError(f"Missing notice: {key}") from error
        if not isinstance(notice, str) or "개인정보" not in notice:
            raise ValueError(f"Missing notice: {key}")
        if [field.get("id") for field in fields[1:]] != ["versions", *ids, "evidence"]:
            raise ValueError(f"Unexpected fields: {key}")
        for index, field in enumerate(fields[1:]):
            attributes = field.get("attributes")
            label = attributes.get("label") if isinstance(attributes, dict) else None
            validations = field.get("validations", {})
            if (
                field.get("type") != ("input" if index == 0 else "textarea")
                or not isinstance(label, str)
                or not HANGUL.search(label)
                or not isinstance(validations, dict)
                or validations.get("required", False) is not (index < 3)
            ):
                raise ValueError(f"Invalid input: {field['id']}")


def main():
    contents = check_tree()

    # The script lives alongside the workflow, outside the tools namespace.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tools import catalog, publication

    try:
        publication.check_index()
    except (OSError, ValueError, ET.ParseError, subprocess.CalledProcessError) as error:
        raise ValueError(f"Invalid staged catalog: {error}") from error

    readme = contents["README.md"]
    if "개발, 번역, 검수, 테스트와 문서 작성에 AI를 사용했습니다." not in readme:
        raise ValueError("Missing disclosure")
    for path in SCREENSHOTS:
        if f"]({path})" not in readme or not contents[path].startswith(b"\xff\xd8\xff"):
            raise ValueError(f"Missing screenshot: {path}")
    check_forms(contents, readme, catalog.unique)
    print("Public files, screenshots and Korean forms verified.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error
