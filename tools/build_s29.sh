#!/usr/bin/env bash
# A research extension. No flash files or physical drives needed.
set -euo pipefail
project="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project"
source "$HOME/ml700d-work/env.sh"
export PYTHONDONTWRITEBYTECODE=1 SOURCE_DATE_EPOCH=1797848100 TZ=UTC
base="$project/build/700D.115-s28"
out="${1:-$project/build/700D.115-s29}"
os="$project/firmware/s29"
archive="$project/vendor/magiclantern-ed3e7c0df.tar.gz"
(cd "$base" && sha256sum -c --quiet "$project/firmware/s28/release.sha256")
echo "d1260b057240966c543e25409c1a704d670fe746934928702ffee21bcd2f6eb4  $archive" | sha256sum -c -
src=$(mktemp -d "$HOME/ml700d-work/watch.XXXXXXXX")
echo "Workspace: $src"
tar xzf "$archive" --strip-components=1 -C "$src"
(cd "$src" && patch --silent -p1 --fuzz=0 < "$project/firmware/s28/700D.115.patch")
cp -r "$os/jpwatch" "$src/modules/"
make -C "$src/modules/jpwatch" -j2 ARM_BINPATH="$ARM_BINPATH"
mo="$src/modules/jpwatch/build/jpwatch.mo"
arm-none-eabi-size "$mo"
arm-none-eabi-nm -u "$mo" | awk '{print $NF}' | sort > "$src/imports"
awk '{print $2}' "$base/ML/modules/700D_115.sym" | sort > "$src/exports"
comm -23 "$src/imports" "$src/exports" > "$src/missing"
if test -s "$src/missing";then cat "$src/missing";exit 1;fi
mkdir -p "$out"
cp -r "$base/." "$out/"
cp "$mo" "$out/ML/modules/"
python3 -B tools/pack_language.py "$out/ML/data/zh_cn.bin" --mode s29
cat "$os/notice.txt" "$base/ML/FILM/READ.ME" > "$out/ML/FILM/READ.ME"
(cd "$out" && find autoexec.bin ML -type f -print0 | sort -z | xargs -0 sha256sum) > "$src/payload.sha256"
test "$(wc -l < "$src/payload.sha256")" = 87
echo "$src" > "$HOME/ml700d-work/jpwatch.path"
sha256sum "$out/ML/modules/jpwatch.mo"
