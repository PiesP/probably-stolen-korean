"""Check the staged public snapshot and project verified working records onto it."""

import hashlib
import json
import re
import subprocess
import unicodedata
import xml.etree.ElementTree as ET

from tools import catalog
from tools.assets import DLL_PATH

# Reviewed names, units, keyboard labels and abbreviations. Review new Latin
# fragments explicitly, including English appended to otherwise Korean text.
_REVIEWED_WORDS = """A AFP AI APDS Alt C Ctrl D DLL DNA EDC EMG ESSENCE Esc FPS GP H
HIVEMIND HydraTech I IGN II III IV IX L LED Linux M MBS MNSL MSG Mk Mods N O P
PEAT RNR S SR SYNC Space Steam Tab UI WLD X ZHS Zapsplat g in kJ kcal mL ml mm
mod n scan tinyBuild ul x"""
LATIN = set(_REVIEWED_WORDS.split()) | {
    "Bowen Peng",
    "HIVEMIND AR",
    "Probably Stolen",
    "Questing Goose Studio",
}
NEUTRAL = {
    " -{0}",
    "({0}/{1})",
    "+",
    ", ",
    "-",
    "...",
    ".22 SR",
    ".45 AFP",
    "10mm",
    "25mm",
    "50%",
    "<",
    ">",
    "P",
    "S",
    "{0} kcal",
    "{0} {1} {2}",
    "{0}%",
    "{0}: {1}",
    "{0}: {1}/{2}",
    "{0} ×{1}",
    "{0}/{1}",
}
# Only these exact runtime matching inputs may contain untranslated UI text.
MATCHERS = "2909675a60ea1cf2a65b4ce1e472674aedb6889bc8b8f61e7aefc7cc606cc260"


def check_text(text):
    if not isinstance(text, str) or catalog.signature(text) is None:
        raise ValueError("Invalid translation or markup")
    if text in NEUTRAL:
        return
    for token in catalog.signature(text)[1]:
        if token not in {
            "<b>",
            "</b>",
            "<i>",
            "</i>",
            "<u>",
            "</u>",
            "<color=#CC4849>",
            "</color>",
            "</wave>",
            "</slide>",
            '<sprite name="c" tint=1 >',
            "<wave a=0.25>",
            "<slide a=0.25>",
        }:
            raise ValueError("Review changed markup arguments")
    plain = unicodedata.normalize("NFKC", catalog.TOKEN.sub(" ", text))
    if not re.search("[가-힣]", plain) or any(
        word not in LATIN for word in re.findall(r"[A-Za-z]+(?: +[A-Za-z]+)*", plain)
    ):
        raise ValueError("Unreviewed English or untranslated text")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|\r(?!\n)|[A-Za-z0-9+/]{64}", text):
        raise ValueError("Unexpected binary or encoded content")


def check_panel(labels):
    matchers = {k: v for k, v in labels.items() if not re.search("[가-힣]", v)}
    if catalog.fingerprint(json.dumps(matchers, sort_keys=True)) != MATCHERS:
        raise ValueError("Review changed UI matchers")
    for key, text in labels.items():
        if key not in matchers:
            check_text(text)
    return set(matchers.values())


def validate(data):
    if not isinstance(data, dict) or not data:
        raise ValueError("Invalid public catalog")
    for table, rows in data.items():
        if (
            not re.fullmatch(r"[A-Za-z0-9_.]+", table)
            or not isinstance(rows, dict)
            or not rows
        ):
            raise ValueError("Invalid public table")
        for key, entry in rows.items():
            if (
                not re.fullmatch(r"[A-Za-z0-9_.]+", key)
                or not isinstance(entry, dict)
                or set(entry) != {"id", "sourceHash", "text"}
                or not isinstance(entry["id"], str)
                or not re.fullmatch(r"-?[0-9]+", entry["id"])
                or not isinstance(entry["sourceHash"], str)
                or not re.fullmatch(r"[a-f0-9]{64}", entry["sourceHash"])
            ):
                raise ValueError("Invalid public record")
            try:
                check_text(entry["text"])
            except ValueError as error:
                raise ValueError(f"{error} at {table}/{key}") from error


def check_originals(source, matchers, files):
    # The compiler stores string literals in UTF-16. Check text members too.
    dll = files[DLL_PATH]
    documents = [v for k, v in files.items() if not k.endswith(".dll")]
    for table, rows in source.items():
        for key, row in rows.items():
            value = row["source"].strip()
            if not re.search(r"[A-Za-z]{3,}\s+[A-Za-z]{2,}", value):
                continue
            if (value not in matchers and value.encode("utf-16le") in dll) or any(
                value.encode() in data for data in documents
            ):
                raise ValueError(f"Original English phrase in package at {table}/{key}")


def snapshot(source, entries):
    # Do not copy unknown fields, even from a previously validated worksheet.
    data = {}
    if entries.keys() != source.keys():
        raise ValueError("Unexpected table set")
    for table in entries:
        rows = source[table]
        if entries[table].keys() != rows.keys():
            raise ValueError("Unexpected key set")
        data[table] = {}
        for key, entry in entries[table].items():
            row = rows[key]
            text = entry["text"]
            if not catalog.matches(row, entry) or not catalog.valid_entry(
                table, key, row, text
            ):
                raise ValueError(f"Invalid source binding at {table}/{key}")
            if (
                text not in NEUTRAL
                and text.strip().casefold() == row["source"].strip().casefold()
            ):
                raise ValueError(f"Original text at {table}/{key}")
            data[table][key] = {k: entry[k] for k in ("id", "sourceHash", "text")}
    validate(data)
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def files(raw, manifest):
    version = ET.fromstring(manifest).findtext("ModVersion", "")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Invalid catalog version")
    return {
        "catalog/ko.json": raw,
        "catalog/ko.sha256": f"# v{version}\n{hashlib.sha256(raw).hexdigest()}  ko.json\n".encode(),
    }


def check_snapshot(root, raw):
    expected = files(raw, (root / "mod/manifest.xml").read_bytes())
    if any((root / name).read_bytes() != content for name, content in expected.items()):
        raise ValueError("Stale public catalog or pin")


def check_index():
    def staged(path):
        return subprocess.check_output(["git", "show", ":" + path])

    raw = staged("catalog/ko.json")
    if (
        staged("catalog/ko.sha256")
        != files(raw, staged("mod/manifest.xml"))["catalog/ko.sha256"]
    ):
        raise ValueError("Unreviewed catalog export or version")
    data = json.loads(raw.decode(), object_pairs_hook=catalog.unique)
    validate(data)
    if len(data) != 14 or sum(map(len, data.values())) != 7438:
        raise ValueError("Unexpected catalog coverage")


if __name__ == "__main__":
    check_index()
