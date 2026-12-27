"""Check the staged public snapshot and project verified working records onto it."""

import hashlib
import json
import re
import struct
import subprocess
import unicodedata
import xml.etree.ElementTree as ET

from tools import catalog
from tools.assets import DLL_PATH, encoded_text_asset, managed_metadata

# Reviewed names, units, keyboard labels and abbreviations. Review new Latin
# fragments explicitly, including English appended to otherwise Korean text.
_REVIEWED_WORDS = """A AFP AI APDS Alt C Ctrl D DLL DNA EDC EMG ESSENCE Esc FPS GP H
HIVEMIND HydraTech I IGN II III IV IX L LED Linux M MBS MNSL MSG Mk Mods N O P
PEAT RNR S SR SYNC Space Steam Tab UI WLD X ZHS Zapsplat g in kJ kcal mL ml mm
mod n scan tinyBuild ul x Shift Enter Spacebar Backspace MB GB KB HP kg km cm ms Hz XP"""
LATIN = set(_REVIEWED_WORDS.split())
NAMES = {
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


def neutral(text):
    # Numeric readouts and placeholder-only strings need no Korean letter.
    display = catalog.TOKEN.sub(lambda m: "0" if m[0].startswith("{") else "", text)
    return text in NEUTRAL or bool(
        re.fullmatch(
            r"[\d\s.,:;!?…%+×/()\[\]−–-]+(?:kcal|mm|mL|ml|kg|MB|GB|KB|HP|XP|km|cm|ms|Hz)?",
            display,
        )
        and re.search(r"\d|[!?…]", display)
    )


def check_text(text):
    signature = catalog.signature(text) if isinstance(text, str) else None
    if signature is None or not text.strip():
        raise ValueError("Invalid translation or markup")
    if any(
        unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in text if c not in "\n\r\t"
    ) or re.search(r"\r(?!\n)|[A-Za-z0-9+/]{64}", text):
        raise ValueError("Unexpected binary or encoded content")
    if text in ("<", ">"):
        return
    stack = []
    for token in signature[1]:
        if re.fullmatch(
            r'<sprite(?:=[0-9]+| (?:name="[A-Za-z0-9_.-]+"|index=[0-9]+)(?: tint=[01])?) *>',
            token,
        ):
            continue
        if not re.fullmatch(
            r"</?(?:b|u|i)>|</(?:color|wave|slide)>|<color=#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?>|<(?:wave|slide) a=[0-9]+(?:\.[0-9]+)?>",
            token,
        ):
            raise ValueError("Review changed markup arguments")
        name = re.match(r"</?([a-z]+)", token)[1]
        if token.startswith("</"):
            if not stack or stack.pop() != name:
                raise ValueError("Crossed or unmatched markup")
        else:
            stack.append(name)
    if stack:
        raise ValueError("Unclosed markup")
    if neutral(text):
        return
    plain = unicodedata.normalize("NFKC", catalog.TOKEN.sub(" ", text))
    if re.search(r"[A-Za-z][\u0370-\u052f]|[\u0370-\u052f][A-Za-z]", plain):
        raise ValueError("Mixed scripts in Latin token")
    for name in NAMES:
        plain = re.sub(r"(?<![a-zA-Z])" + re.escape(name) + r"(?![a-zA-Z])", " ", plain)
    if not re.search("[가-힣ㄱ-ㅎㅏ-ㅣᄀ-ᇿ]", plain) or any(
        word not in LATIN for word in re.findall(r"[A-Za-z]+", plain)
    ):
        raise ValueError("Unreviewed English or untranslated text")


def check_panel(labels):
    # PanelText.cs maps these inputs to separate translated outputs.
    keys = {f"label{i}" for i in (0, 1, 4, 6, 8, 10, 12, 14, 16, 18)}
    matchers = {k: v for k, v in labels.items() if k in keys}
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
            not re.fullmatch(r"[A-Za-z0-9_.-]+(?: [A-Za-z0-9_.-]+)*", table)
            or not isinstance(rows, dict)
            or not rows
        ):
            raise ValueError("Invalid public table")
        for key, entry in rows.items():
            if (
                not re.fullmatch(r"[A-Za-z0-9_.-][A-Za-z0-9_.:/-]*", key)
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


def user_strings(metadata):
    """Read length-prefixed UTF-16 literals in the CLR #US stream."""
    try:
        offset = 16 + struct.unpack_from("<I", metadata, 12)[0]
        count = struct.unpack_from("<H", metadata, offset + 2)[0]
        offset += 4
        for _ in range(count):
            start, size = struct.unpack_from("<II", metadata, offset)
            end = metadata.index(0, offset + 8)
            if metadata[offset + 8 : end] == b"#US":
                break
            offset = (end + 4) & ~3
        else:
            raise ValueError("Missing user strings")
        heap = metadata[start : start + size]
        if len(heap) != size or not heap.startswith(b"\0"):
            raise ValueError("Invalid string heap")
        pos = 1
        while pos < len(heap):
            first = heap[pos]
            if not first:
                pos += 1
                continue
            if first < 128:
                width, mask = 1, 0x7F
            elif first < 192:
                width, mask = 2, 0x3FFF
            elif first < 224:
                width, mask = 4, 0x1FFFFFFF
            else:
                raise ValueError("Invalid literal prefix")
            length = int.from_bytes(heap[pos : pos + width], "big") & mask
            pos += width
            if length % 2 != 1 or pos + length > size or heap[pos + length - 1] > 1:
                raise ValueError("Invalid literal length")
            yield heap[pos : pos + length - 1].decode("utf-16le")
            pos += length
    except (struct.error, ValueError) as error:
        raise ValueError("Invalid managed user strings") from error


def words(text):
    plain = unicodedata.normalize("NFKC", catalog.TOKEN.sub(" ", text)).casefold()
    return tuple(re.findall(r"[a-z0-9_]+|[^\W\da-z_]+", plain))


def originals(source):
    index = {}
    for table, rows in source.items():
        for key, row in rows.items():
            value = row["source"]
            if not re.search("[a-zA-Z]{2}", catalog.TOKEN.sub("", value)) or neutral(
                value
            ):
                continue
            tokens = words(value)
            index.setdefault(tokens[0], {})[tokens] = (table, key)
    return index


# Common words in the mod's own diagnostics, XML and installation guide
# can coincide with short source labels. Never exempt a whole phrase.
OVERLAPS = {word.casefold() for word in LATIN} | {
    "active",
    "activate",
    "and",
    "author",
    "base",
    "capabilities",
    "for",
    "load",
    "localization",
    "name",
    "or",
    "other",
    "select",
    "status",
    "to",
    "unavailable",
    "use",
    "version",
}


# Existing product credits and framework diagnostics may also become
# source labels after an update. Only allow them in their reviewed context.
PACKAGE_WORDS = OVERLAPS | {
    "korean",
    "game",
    "language",
    "menu",
    "translation",
    "workshop",
    "english",
    "restart",
    "windows",
}
CREDITS = {words(name) for name in NAMES}


def screen(index, text, *, package=False):
    tokens = words(text)
    for i, word in enumerate(tokens):
        for pattern, (table, key) in index.get(word, {}).items():
            if len(tokens) > len(pattern):
                if len(pattern) == 1 and word in (
                    PACKAGE_WORDS if package else OVERLAPS
                ):
                    continue
                if pattern in CREDITS:
                    continue
            if tokens[i : i + len(pattern)] == pattern:
                raise ValueError(f"Original English text at {table}/{key}")


def check_originals(source, matchers, files):
    index = originals(source)
    # Keys, object names and the language fallback are also string literals.
    identifiers = (
        set(source)
        | {key for rows in source.values() for key in rows}
        | {"Version", "Info", "Message", "Korean"}
    )
    for text in user_strings(managed_metadata(files[DLL_PATH])):
        if encoded_text_asset(text.encode()):
            raise ValueError("Encoded asset in managed literal")
        if text not in identifiers and text not in matchers:
            screen(index, text, package=True)
    for name, data in files.items():
        if name == DLL_PATH:
            continue
        text = data.decode("utf-8")
        if name.endswith(".xml"):
            screen(index, text, package=True)
            text = "\n".join(ET.fromstring(data).itertext())
        screen(index, text, package=True)
        for line in text.splitlines():
            if len(words(line)) == 1:
                screen(index, line, package=True)


def snapshot(source, entries):
    # Do not copy unknown fields, even from a previously validated worksheet.
    data = {}
    index = originals(source)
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
                not neutral(text)
                and text.strip().casefold() == row["source"].strip().casefold()
            ):
                raise ValueError(f"Original text at {table}/{key}")
            screen(index, text)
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


def binding_record(data):
    # Derive this from a source-verified snapshot. The approved translation
    # signatures already include the narrow source-specific dialogue repairs.
    bindings = []
    formats = []
    for table, rows in sorted(data.items()):
        for key, entry in sorted(rows.items()):
            bindings.append((table, key, entry["id"], entry["sourceHash"]))
            formats.append(catalog.signature(entry["text"]))
    return {
        "bundles": dict(catalog.BUNDLES),
        "tables": {name: len(rows) for name, rows in sorted(data.items())},
        "bindings": catalog.fingerprint(json.dumps(bindings)),
        "formats": catalog.fingerprint(json.dumps(formats)),
    }


def check_bindings(data, lock):
    expected = binding_record(data)
    if (
        isinstance(lock, dict)
        and expected["bindings"] == lock.get("bindings")
        and expected["formats"] != lock.get("formats")
    ):
        raise ValueError("Review changed catalog formatting")
    if expected != lock:
        raise ValueError(
            "Review changed catalog identifiers, bundle pins or source fingerprints"
        )


def check_runtime_keys(data):
    # PanelText indexes these rows directly and supplies one format argument.
    for key in ("load_version", "difficulty_effect_rent_increase"):
        entry = data.get("MainMenu", {}).get(key)
        signature = catalog.signature(entry["text"]) if entry else None
        if not signature or signature[0] != ["{0}"]:
            raise ValueError(f"Review PanelText dependency MainMenu/{key}")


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
    lock = json.loads(staged("catalog/source.json"), object_pairs_hook=catalog.unique)
    check_bindings(data, lock)
    check_runtime_keys(data)


if __name__ == "__main__":
    check_index()
