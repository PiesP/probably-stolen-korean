"""Local translation workflow. Run from the project root with python3 -m tools.update."""

import argparse
import fcntl
import json
import os
import struct
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

from .catalog import (
    fingerprint,
    inputs,
    load_catalog,
    matches,
    read_json,
    record,
    signature,
    source_hash,
    sources,
    valid_entry,
)


def encode(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        "w", dir=path.parent, encoding="utf-8", delete=False
    ) as out:
        tmp = Path(out.name)
        try:
            out.write(encode(value))
            out.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def digest(data):
    return fingerprint(json.dumps(data, sort_keys=True, ensure_ascii=False))


def preserve(folder, value):
    key = digest(value)
    path = folder / (key + ".json")
    if path.exists():
        if read_json(path) != value:
            raise ValueError(f"Damaged snapshot {path}")
    else:
        write(path, value)
    return key


def compare(base, current, catalog):
    counts = Counter(
        dict.fromkeys(("added", "changed", "renamed", "replaced", "unchanged"), 0)
    )
    changes = []
    removed = []
    progress = {}
    for table in sorted(base.keys() | current.keys()):
        old = base.get(table, {})
        now = current.get(table, {})
        translations = catalog.get(table, {})
        by_id = {v["id"]: k for k, v in old.items()}
        totals = Counter()
        live_ids = {v["id"] for v in now.values()}
        for key in sorted(old.keys() - now.keys()):
            if old[key]["id"] in live_ids:
                continue
            removed.append(
                {
                    "table": table,
                    "key": key,
                    "old": old[key],
                    "translation": translations.get(key),
                }
            )
        for key, row in sorted(now.items()):
            prior_key = by_id.get(row["id"], key)
            before = old.get(prior_key)
            saved = translations.get(key)
            fresh = matches(row, saved)
            state = (
                saved["status"]
                if fresh
                else ("needs_review" if saved else "untranslated")
            )
            totals[state] += 1
            if before is None:
                kind = "added"
            elif prior_key != key:
                kind = "renamed"
            elif before["id"] != row["id"]:
                kind = "replaced"
            elif before != row:
                kind = "changed"
            else:
                kind = "unchanged"
            counts[kind] += 1
            # Include pending work even after a rollback to the baseline version.
            if fresh or (kind == "unchanged" and not saved):
                continue
            changes.append(
                {
                    "table": table,
                    "key": key,
                    "change": kind if kind != "unchanged" else "stale",
                    "previousKey": prior_key if before else None,
                    "previousSource": before["source"] if before else None,
                    "id": row["id"],
                    "source": row["source"],
                    "sourceHash": source_hash(row),
                    "contextChanged": bool(
                        before and before["context"] != row["context"]
                    ),
                    "formatChanged": bool(
                        before
                        and signature(before["source"]) != signature(row["source"])
                    ),
                    "supported": signature(row["source"]) is not None,
                    "previous": saved,
                    "renameSuggestion": translations.get(prior_key)
                    if prior_key != key
                    else None,
                    "text": saved["text"] if saved else "",
                    "action": "",
                }
            )
        progress[table] = dict(totals)
    totals = Counter(
        dict.fromkeys(("untranslated", "draft", "reviewed", "needs_review"), 0)
    )
    for group in progress.values():
        totals.update(group)
    return {
        "counts": {**counts, "removed": len(removed), "pending": len(changes)},
        "progress": dict(totals),
        "tables": progress,
        "removed": removed,
    }, changes


def merge(catalog, current, rows):
    # Validate every requested edit before replacing the source file.
    updated = {t: dict(entries) for t, entries in catalog.items()}
    seen = set()
    for item in rows:
        action = item["action"]
        if action == "":
            continue
        table, key = item["table"], item["key"]
        label = f"{table}/{key}"
        if action not in ("draft", "reviewed") or (table, key) in seen:
            raise ValueError(f"Duplicate edit or unknown action for {label}")
        seen.add((table, key))
        row = current.get(table, {}).get(key)
        if (
            not row
            or row["id"] != item["id"]
            or row["source"] != item["source"]
            or source_hash(row) != item["sourceHash"]
        ):
            raise ValueError(f"Stale source for {label}")
        if not valid_entry(table, key, row, item["text"]):
            raise ValueError(f"Invalid format or empty text for {label}")
        new = record(row, item["text"], action)
        existing = updated.setdefault(table, {}).get(key)
        if existing != new and existing != item["previous"]:
            raise ValueError(f"Translation changed since export for {label}")
        updated[table][key] = new
    return updated


def run(
    command,
    folder,
    root=Path(".local/updates"),
    path=None,
    table=None,
):
    if path is None:
        path = inputs() / "ko.json"
    pointer = root / "baseline.json"
    first = not pointer.exists()
    if first and command != "sync":
        raise ValueError("Run sync on the supported game build first")
    current = sources(folder, inspect_only=not first)
    catalog = load_catalog(path)
    snapshot = preserve(root / "snapshots", current)
    if first:
        write(pointer, snapshot)
    base_id = read_json(pointer)
    if (
        not isinstance(base_id, str)
        or len(base_id) != 64
        or any(c not in "0123456789abcdef" for c in base_id)
    ):
        raise ValueError("Invalid baseline reference")
    base = read_json(root / "snapshots" / (base_id + ".json"))
    if digest(base) != base_id:
        raise ValueError("Damaged baseline")
    location = root / (base_id[:16] + "-" + snapshot[:16])
    sheet = location / "changes.json"
    if table is not None:
        if table not in current:
            raise ValueError("Unknown table")
        sheet = location / ("table-" + table + ".json")
    context = {"baseline": base_id, "snapshot": snapshot}
    if command == "apply":
        if not sheet.exists():
            raise ValueError("No worksheet for this snapshot. Run sync first.")
        work = read_json(sheet)
        if any(work[k] != v for k, v in context.items()):
            raise ValueError("Stale worksheet")
        if table and any(row["table"] != table for row in work["rows"]):
            raise ValueError("Wrong worksheet table")
        updated = merge(catalog, current, work["rows"])
        if any(item["action"] for item in work["rows"]):
            preserve(root / "worksheets", work)
        if updated != catalog:
            preserve(root / "history", catalog)
            if load_catalog(path) != catalog:
                raise ValueError("Catalog changed during import")
            write(path, updated)
            catalog = updated
    report, changes = compare(base, current, catalog)
    write(root / "report.json", {**context, **report, "pending": changes})
    if table is not None:
        changes = [
            {
                "table": table,
                "key": key,
                "id": row["id"],
                "source": row["source"],
                "sourceHash": source_hash(row),
                "previous": saved,
                "text": saved["text"] if saved else "",
                "action": "",
            }
            for key, row in sorted(current[table].items())
            for saved in [catalog.get(table, {}).get(key)]
        ]
    if command == "apply":
        # Refresh only submitted rows. Keep unsent edits intact, including partial drafts.
        remaining = []
        for item in work["rows"]:
            if not item["action"]:
                remaining.append(item)
            elif table:
                saved = catalog[table][item["key"]]
                remaining.append({**item, "previous": saved, "action": ""})
        if read_json(sheet) != work:
            raise ValueError(
                "Worksheet changed during import. Check the catalog and retry."
            )
        write(sheet, {**context, "rows": remaining})
    elif command == "refresh" or not sheet.exists():
        if sheet.exists():
            saved = preserve(root / "worksheets", read_json(sheet))
            print("Archived worksheet", root / "worksheets" / (saved + ".json"))
        write(sheet, {**context, "rows": changes})
    print("Changes", report["counts"])
    print("Progress", report["progress"])
    print("Worksheet", sheet)
    if command == "accept":
        if report["counts"]["pending"]:
            raise ValueError("Pending translations remain. Baseline unchanged.")
        write(pointer, snapshot)
        print("Accepted source baseline. Build compatibility pins are unchanged.")
    return sheet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["sync", "apply", "accept", "refresh"])
    parser.add_argument("--table", help="Open a separate full-table worksheet")
    args = parser.parse_args()
    game = Path(
        os.getenv(
            "GAME_DIR",
            "/mnt/c/Program Files (x86)/Steam/steamapps/common/Probably Stolen",
        )
    )
    folder = game / "Probably Stolen_Data/StreamingAssets/aa/StandaloneWindows64"
    try:
        root = inputs() / "updates"
        root.mkdir(parents=True, exist_ok=True)
        with (root / "update.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            run(args.command, folder, root, table=args.table)
    except (ValueError, KeyError, TypeError, OSError, struct.error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
