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
The catalog and panel files are deliberately omitted. The normal build
requires both files and the pinned game bundles.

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
