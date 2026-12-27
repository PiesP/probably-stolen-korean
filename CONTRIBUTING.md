# Development

A single maintainer uses AI assistance to develop and review this mod.
Use the [issue forms](https://github.com/PiesP/probably-stolen-korean/issues/new/choose)
for bug reports, translation feedback and feature requests. External pull
requests and patches are not accepted. The maintainer evaluates feedback
and implements changes. Report vulnerabilities privately through GitHub Security.

Run commands from the repository root on Debian or WSL with Bash, Git,
Python 3.11+, Ruby 3.3 and .NET SDK 8. No game files or private inputs are
needed for the following checks. The last command downloads the pinned
public release into memory and never loads the assembly.

    bash -n tools/build.sh
    python3 -B -m unittest discover -s tests -v
    bash tools/check-generated.sh
    ruby .github/check-pages.rb
    python3 .github/check-release.py

Stage only intended files. Run the Ruby check before committing. It checks
the Git index against an exact file list and rejects common data signatures.
Review the staged diff and every outgoing commit yourself. CI runs after a
push and cannot prevent disclosure. Never submit a game installation,
translation worksheet, generated C#, compiled binary or private logs.
Use the Korean issue forms linked in the README for individual corrections.

## Korean catalog

[The Korean snapshot](catalog/ko.json) follows the [reviewed game tables](catalog/source.json).
Look up a table, then a string key. Each record
contains only the numeric ID as a string (`id`), a fingerprint of the source
and context (`sourceHash`) and the Korean translation (`text`). Keep IDs as
strings to avoid rounding. See [rights and attribution](NOTICE.md).

For corrections, report the table and key if known, the displayed Korean
text and the scene. Do not attach game files or paste source tables.

The maintainer candidate workflow generates the snapshot and its
[version and SHA-256](catalog/ko.sha256) from the same verified inputs as
the mod. Review both files in the release PR. The snapshot follows the
manifest version, which can be ahead of the live download during rollout.
Run the Ruby check with all intended changes staged. It checks the staged
version, digest, schema, counts, markup and reviewed Latin fragments.
The independent source record binds the reviewed bundle digests, table
sizes, keys, IDs, source fingerprints and formatting signatures. The
candidate workflow prepares it from a complete source-checked export
after a game update. A translation-only change must leave it unchanged.
Review all changes against the installed game before pushing.
Keep placeholder types and repetition counts intact. Argument order can
change. Preserve the exact tag sequence and attributes. Check renamed
keys used by PanelText.cs before releasing. The version and rent labels
each take a single plain argument. Revisit their callers if that changes.

Recheck screenshot provenance before changing an image pin.
Never regenerate a digest by hand to clear an error.

Before pushing, run the full local candidate check with pinned game data.
It compares the entire export with the working records, checks source
fingerprints and formatting, and screens the package for English source
phrases and embedded assets. The local check reads managed string literals
without loading the mod. It compares normalized words, allowing the exact
UI matchers, runtime identifiers, neutral formats and reviewed common words
in context. Review new names, units and legitimate unchanged labels
individually. ZIP checks reject extra data. Resource checks expect the
Roslyn version record and screen for known file headers, including common
Base64 and hex forms. Review the staged files and release contents as well.
These checks cannot recognize every transformation of an asset. Public CI cannot
compare against a private game installation. A checksum alone cannot
detect an unsafe export with a newly computed checksum.

## Local compiler check

Install liblz4.so.1 and set GAME_DIR to the Windows game directory in WSL
if Steam is installed outside its usual location. Run:

    bash tools/build.sh --check

This compiles the runtime against installed managed assemblies with synthetic
labels and a sample catalog. It discards the result without touching any
existing payload. It does not test gameplay or translation accuracy.

## Maintainer builds

Keep PSK_INPUTS pointed at a private directory outside Git, or use the ignored
.local/inputs directory. Back up the directory before editing. The required
files are ko.json (table, key, then id, sourceHash, text and status) and
panel.json (the 20 label slots in src/PanelText.cs without the @ prefix).
Each panel value is a literal string. The generator escapes them for C#.
The public snapshot omits review status and cannot replace the working
catalog. Both working files stay private. The normal build requires both
files and the pinned game bundles.

    bash tools/build.sh
    python3 -m tools.package

Packaging requires a clean commit, exact game build and assembly, complete
coverage and successful tests. It verifies build checksums, ZIP entries and
contents before saving locally under dist/releases. Never publish a local
build under an existing release tag. Compare the ZIP hash with the approved
release hash when reproducing a release.

Before updating the game run python3 -m tools.update sync on the supported
version. Repeat after the update. Inspect the private report and worksheet
under the input directory. Edit only text and action (draft or reviewed).
Use python3 -m tools.update apply for that snapshot. Use sync --table TABLE
and apply --table TABLE for a named collection. The refresh command rebuilds
the worksheet after preserving the previous file. Run accept only after
resolving pending changes. It does not change compatibility pins. Recheck
bundle hashes, assembly, manifest, documentation and gameplay separately.
