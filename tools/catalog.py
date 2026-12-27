"""Inspect compatible UnityFS tables. Only pinned bundles may feed a build."""

import ctypes
import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

BUNDLES = {
    "english": "38273b7c07e4f0b96e2305ac267e09734f8f21fac8535074fa38d2f92cbeac3a",
    "shared": "9c53c006bb9f329e403dbbefe31d477be9d59636729612b13a5b6d398199a71e",
    "korean": "4937c7d64ccb2fd0dd513c3c91575506f873315702b9ee2adac459e313f7a0e5",
}


def unpack(data, size):
    if not 0 < size <= 8 * 1024 * 1024:
        raise ValueError("Invalid LZ4 output size")
    output = ctypes.create_string_buffer(size)
    decode = ctypes.CDLL("liblz4.so.1").LZ4_decompress_safe
    if decode(data, output, len(data), size) != size:
        raise ValueError("Invalid LZ4 block")
    return output.raw


def asset(folder, name, *, inspect_only=False):
    (path,) = folder.glob(f"localization-*{name}*.bundle")
    data = path.read_bytes()
    if not inspect_only and hashlib.sha256(data).hexdigest() != BUNDLES[name]:
        raise ValueError(
            f"Unknown {name} bundle. Review the game update before building."
        )
    header = b"UnityFS\0\0\0\0\x085.x.x\0" + b"2021.3.45f2\0"
    if not data.startswith(header) or len(data) < 64:
        raise ValueError("Unsupported UnityFS header")
    length, compressed, size, flags = struct.unpack_from(">QIII", data, 30)
    if length != len(data) or flags != 0x243:
        raise ValueError("Unsupported UnityFS layout")
    directory = unpack(data[64 : 64 + compressed], size)
    offset = (64 + compressed + 15) & ~15
    result = bytearray()
    count = struct.unpack_from(">I", directory, 16)[0]
    if not 1 <= count <= 256:
        raise ValueError("Unexpected block count")
    for index in range(count):
        size, length, flags = struct.unpack_from(">IIH", directory, 20 + index * 10)
        if flags not in (0, 2, 3) or size > 131072 or offset + length > len(data):
            raise ValueError("Unsupported UnityFS block")
        block = data[offset : offset + length]
        if flags == 0 and length != size:
            raise ValueError("Invalid raw block")
        result.extend(unpack(block, size) if flags else block)
        offset += length
    if offset != len(data):
        raise ValueError("Unexpected trailing data")
    return result


def tables(data, name):
    suffix = {"english": b"_en", "korean": b"_ko", "shared": b" Shared Data"}[name]
    result = {}

    def number(fmt="I"):
        nonlocal pos
        (value,) = struct.unpack_from("<" + fmt, data, pos)
        pos += struct.calcsize("<" + fmt)
        return value

    def string():
        nonlocal pos
        length = number()
        if pos + length > len(data):
            raise ValueError("Truncated string")
        value = data[pos : pos + length].decode()
        pos = (pos + length + 3) & ~3
        return value

    def metadata():
        nonlocal pos
        count = number()
        start = pos
        pos += count * 8
        if pos > len(data):
            raise ValueError("Truncated metadata")
        return data[start:pos].hex()

    names = re.findall(rb"/([^/\x00]+)" + suffix + rb"\.asset", data)
    if not names or len(set(names)) != len(names):
        raise ValueError("Missing or duplicate table paths")
    for raw_name in names:
        table = raw_name.decode()
        if not re.fullmatch(r"[A-Za-z0-9_. -]+", table):
            raise ValueError(f"Unsupported table name {table!r}")
        label = raw_name + suffix
        prefix = struct.pack("<I", len(label)) + label
        if data.count(prefix) != 1:
            raise ValueError(f"Missing or duplicate table {table}")
        pos = data.index(prefix)
        string()
        identity = string()
        expected = table if name == "shared" else suffix[1:].decode()
        if identity != expected:
            raise ValueError(f"Wrong locale or collection in {table}")
        if name == "shared":
            collection = string()
            if not re.fullmatch("[0-9a-fA-F]{32}", collection):
                raise ValueError(f"Invalid GUID in {table}")
        else:
            pos += 12  # SharedTableData reference
            collection = metadata()
        entries = {}
        for _ in range(number()):
            key = number("q")
            if key in entries:
                raise ValueError(f"Duplicate ID in {table}")
            entries[key] = (string(), collection, metadata())
        result[table] = entries
    return result


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


TOKEN = re.compile(
    r"\{(?:[0-9]+(?::(?:[dDfFnNpP][0-9]{0,2}|(?:#,##)?0(?:\.[0#]{1,8})?%?))?|count)\}"
    r"|</?(?:b|i|u|color|sprite|wave|slide)(?:[ =][^<>{}\n]*)?>"
)


def signature(text):
    if text in ("<", ">"):
        return [], [text]
    if re.search(r"[{}<>]", TOKEN.sub("", text)):
        return None
    tokens = TOKEN.findall(text)
    return sorted(x for x in tokens if x.startswith("{")), [
        x for x in tokens if x.startswith("<")
    ]


def valid(original, text):
    expected = signature(original)
    return (
        isinstance(text, str)
        and bool(text.strip())
        and expected is not None
        and expected == signature(text)
    )


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()


def sources(folder, *, inspect_only=False):
    en, shared, ko = (
        tables(asset(folder, name, inspect_only=inspect_only), name) for name in BUNDLES
    )
    if en.keys() != ko.keys() or en.keys() != shared.keys():
        raise ValueError("Incomplete table set")
    source = {}
    for table, entries in en.items():
        keys = shared[table]
        if entries.keys() != keys.keys() or ko[table].keys() - entries.keys():
            raise ValueError(f"Shared ID mismatch in {table}")
        source[table] = {}
        for i, (text, _, meta) in entries.items():
            key, guid, shared_meta = keys[i]
            if not key.strip() or key in source[table]:
                raise ValueError(f"Invalid or duplicate key in {table}")
            source[table][key] = {
                "id": str(i),
                "source": text,
                "context": [guid, shared_meta, meta],
            }
    return source


def source_hash(row):
    return fingerprint(json.dumps([row["source"], row["context"]], ensure_ascii=False))


# Only these English rows on build 27617545 have crossed or missing closing tags.
_DIALOGUE_REPAIRS = {
    "4a3b0d258684efd0e02f7a7dc9e3f7cfd0124b2c09f750b705dc563ba2241fda": "order",
    "a988fac562b32750722b9dda14f03fa81bb8799ca57f60e2fdfa3e523da871dc": "order",
    "0d148f1a06b28076e27c48233a37ba338cb4910e3556f493cbe6925aaf398197": "close",
}


def valid_entry(table, key, row, text):
    original = row["source"]
    if table == "Dialogue" and (
        repair := _DIALOGUE_REPAIRS.get(fingerprint(key + ":" + source_hash(row)))
    ):
        if repair == "close":
            head, _, tail = original.rpartition("<b>")
            original = head + "</b>" + tail
        else:
            original = original.replace("</u></b>", "</b></u>")
    return valid(original, text)


def record(row, text, status):
    return {
        "id": row["id"],
        "sourceHash": source_hash(row),
        "text": text,
        "status": status,
    }


def matches(row, entry):
    return (
        row is not None
        and entry is not None
        and entry["id"] == row["id"]
        and entry["sourceHash"] == source_hash(row)
    )


def load_catalog(path):
    data = read_json(path)
    if not isinstance(data, dict):
        raise TypeError("Invalid catalog")
    for table, entries in data.items():
        if not isinstance(entries, dict):
            raise TypeError(f"Invalid table {table}")
        for key, entry in entries.items():
            if (
                not isinstance(entry, dict)
                or set(entry) != {"id", "sourceHash", "text", "status"}
                or entry["status"] not in ("draft", "reviewed")
                or not isinstance(entry["text"], str)
                or not entry["text"].strip()
                or not isinstance(entry["sourceHash"], str)
                or not isinstance(entry["id"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", entry["sourceHash"])
                or not re.fullmatch(r"-?\d+", entry["id"])
            ):
                raise ValueError(f"Invalid record for {table}/{key}")
    return data


def inputs():
    return Path(os.environ.get("PSK_INPUTS") or ".local/inputs")


def render_panel(template, labels):
    pattern = re.compile(r'"@(label[0-9]+)"')
    if (
        not isinstance(labels, dict)
        or set(labels) != set(pattern.findall(template))
        or not all(isinstance(v, str) and v.strip() for v in labels.values())
    ):
        raise ValueError("Invalid panel labels")
    return pattern.sub(lambda m: json.dumps(labels[m[1]], ensure_ascii=False), template)


def generate(folder, output):
    if not all((inputs() / name).is_file() for name in ("ko.json", "panel.json")):
        raise SystemExit(
            "Missing private inputs. Set PSK_INPUTS or run python3 -B -m tools.build --check."
        )
    data = load_catalog(inputs() / "ko.json")
    source = sources(folder)
    panel = render_panel(
        Path("src/PanelText.cs").read_text(), read_json(inputs() / "panel.json")
    )
    output.with_name("PanelText.cs").write_text(panel, encoding="utf-8")
    emit(source, data, output)


def emit(source, data, output):
    rows = []
    for table, entries in data.items():
        for key, entry in entries.items():
            row = source.get(table, {}).get(key)
            if not matches(row, entry):
                print(f"Using fallback for stale or removed {table}/{key}")
                continue
            text = entry["text"]
            if not valid_entry(table, key, row, text):
                raise ValueError(f"Invalid translation for {table}/{key}")
            rows.append(
                "            { ("
                + json.dumps(table)
                + ", "
                + json.dumps(key)
                + "), "
                + json.dumps(text, ensure_ascii=False)
                + " },"
            )
    names = ", ".join(map(json.dumps, sorted(source)))
    output.write_text(
        "using System.Collections.Generic;\ninternal static class Catalog {\n"
        "    internal static readonly string[] Tables = { " + names + " };\n"
        "    internal static readonly Dictionary<(string,string),string> Rows = new() {\n"
        + "\n".join(rows)
        + "\n    };\n}\n",
        encoding="utf-8",
    )
    print(f"{len(rows)} translations / {sum(map(len, source.values()))} source entries")


if __name__ == "__main__":
    generate(Path(sys.argv[1]), Path(sys.argv[2]))
