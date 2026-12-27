#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
game=${GAME_DIR:-'/mnt/c/Program Files (x86)/Steam/steamapps/common/Probably Stolen'}
managed="$game/Probably Stolen_Data/Managed"
out=dist/ProbablyStolenKorean
if [[ $# -gt 1 || ( $# -eq 1 && $1 != --check ) ]]; then
    echo "Usage: bash tools/build.sh [--check]" >&2
    exit 2
fi
mkdir -p dist
stage=$(mktemp -d "$PWD/dist/.build.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
if [[ ${1:-} == --check ]]; then
    python3 -m tools.smoke "$stage"
else
    python3 tools/catalog.py "$game/Probably Stolen_Data/StreamingAssets/aa/StandaloneWindows64" "$stage/Catalog.cs"
fi
sdk=$(dotnet --list-sdks | awk '/^8[.]/{gsub(/\[|\]/,"",$2); path=$2"/"$1} END{print path}')
[[ -n "$sdk" ]] || { echo ".NET SDK 8 required" >&2; exit 1; }
refs=()
for lib in mscorlib netstandard System System.Core Assembly-CSharp UnityEngine UnityEngine.CoreModule Unity.ResourceManager Unity.Localization UnityEngine.UI UnityEngine.UIModule Unity.TextMeshPro; do
    refs+=("-r:$managed/$lib.dll")
done
dotnet "$sdk/Roslyn/bincore/csc.dll" -noconfig -nostdlib -nologo -target:library -langversion:9 \
    -deterministic -optimize+ -warnaserror+ "-pathmap:$stage=$PWD/.local/cache" \
    "${refs[@]}" src/ModEntry.cs src/Compatibility.cs "$stage/PanelText.cs" "$stage/Catalog.cs" \
    "-out:$stage/ProbablyStolenKorean.dll"
if [[ ${1:-} == --check ]]; then
    echo "Runtime compiled with synthetic inputs. No mod installed or published."
    exit 0
fi
cp mod/manifest.xml "$stage/manifest.xml"

# Keep publication and checksum readback together when builds overlap.
exec 9>dist/.build.lock
flock 9
mkdir -p "$out"
mv -T -- "$stage/manifest.xml" "$out/manifest.xml"
mv -T -- "$stage/ProbablyStolenKorean.dll" "$out/ProbablyStolenKorean.dll"
sha256sum "$out/"{manifest.xml,ProbablyStolenKorean.dll}
