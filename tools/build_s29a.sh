#!/usr/bin/env bash
# Standalone generation. All work is in a fresh source tree; never touch a card.
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
work="$HOME/ml700d-work"
os="$project/firmware/s28"
delta="$project/firmware/s29a"
out="${1:-$project/build/700D.115-s29a}"
out=$(realpath -m "$out")
if [[ -x "$work/env/usr/bin/arm-none-eabi-gcc" ]]; then
    export PATH="$work/env/usr/bin:$PATH"
    export PYTHONPATH="$work/env/usr/lib/python3/dist-packages:${PYTHONPATH:-}"
    export LD_LIBRARY_PATH="$work/env/usr/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"
fi
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-1797848100}
export PYTHONDONTWRITEBYTECODE=1 TZ=UTC
[[ $SOURCE_DATE_EPOCH =~ ^[0-9]+$ ]]
toolchain=$(dirname "$(command -v arm-none-eabi-gcc)")
archive="$project/vendor/magiclantern-ed3e7c0df.tar.gz"
echo "d1260b057240966c543e25409c1a704d670fe746934928702ffee21bcd2f6eb4  $archive" | sha256sum -c -
mkdir -p "$work"
src=$(mktemp -d "$work/s29a.XXXXXXXX")
echo "Source and log: $src"
tar xzf "$archive" --strip-components=1 -C "$src"
cd "$src"
patch --silent -p1 --fuzz=0 < "$os/700D.115.patch"
# Keep Studio organized by ownership. Reject aliasing across groups.
declare -A added=()
for f in "$os"/src/*/*.{h,inc}; do
    [[ -f "$f" ]] || continue
    name=${f##*/}
    if [[ -n "${added[$name]:-}" ]]; then echo "Duplicate Studio source: $name" >&2; exit 1; fi
    added[$name]=1
    cp "$f" "src/$name"
done
python3 -B "$os/integrate.py"
python3 -B "$os/ram/apply.py" "$src"
python3 -B "$delta/core/apply.py"
mkdir -p platform/700D.115/build
obj="$src/platform/700D.115/build/jstream"
# Preserve the calibrated S21 output with the accelerated S28 pipeline.
bash "$project/firmware/s28/accel/build.sh" "$obj.o"
python3 "$project/firmware/s28/color/generate.py" "$obj.color.c"
arm-none-eabi-gcc -O2 -ffreestanding -fno-strict-aliasing -fwrapv \
    -mcpu=arm946e-s -marm -mfloat-abi=soft -fno-common -fno-stack-protector \
    -fno-unwind-tables -fno-asynchronous-unwind-tables \
    -I "$project/firmware/s11/color" -I "$project/firmware/s12/color" \
    -c "$obj.color.c" -o "$obj.color"
arm-none-eabi-ld -r -T "$project/firmware/s13/codec.ld" -o "$obj.merged" "$obj.o" "$obj.color"
python3 -B "$os/seal.py" "$obj.merged"
# Keep the temporary compile tree in sync even when an engineer has
# explicitly refreshed the local header for a candidate build.
cp "$os/src/lab/lab_codec.h" "$src/src/lab_codec.h"
cmp "$os/src/lab/lab_codec.h" "$src/src/lab_codec.h"
cp "$obj.merged" "$obj.o"
cd platform/700D.115
if ! make -j6 CONFIG_QEMU=n VERSION=700D.115-S29.1 ARM_BINPATH="$toolchain" >"$src/make.log" 2>&1; then
    grep -E 'error:|Error |undefined reference' "$src/make.log" | head -30 || true
    tail -10 "$src/make.log"
    exit 1
fi
arm-none-eabi-size build/magiclantern
ml=build/zip/ML
mkdir -p "$ml/FILM/"{OUT,BACKUP}
python3 "$project/tools/pack_language.py" "$ml/data/zh_cn.bin" --mode s29a
python3 -B "$os/pack_shelf.py" "$ml/data/shelf.dat"
cp "$project/firmware/s9/iris/dials.dat" "$ml/data/"
cp "$project/firmware/s8/DejaVu.txt" "$ml/fonts/"
cp "$project/firmware/assets/FusionPixel-OFL.txt" "$ml/fonts/OFL.txt"
cp "$project/firmware/assets/COPYING" "$ml/"
cp "$obj.o" "$ml/FILM/JSTREAM.MO"
cp -r "$project/firmware/s11/color/pack/." "$ml/FILM/"
cp "$project/firmware/s11/jpeg/IJG.txt" "$ml/FILM/ORIGINAL/IJG.TXT"
cp "$project/firmware/s10/experiments/looks.bin" "$ml/FILM/LIVE.BIN"
python3 -B "$os/lv_guides.py" "$ml/cropmks"
cat "$delta/notice.txt" "$os/READ.ME" > "$ml/FILM/READ.ME"
cp -r "$delta/jpwatch" "$src/modules/"
make -C "$src/modules/jpwatch" -j2 ARM_BINPATH="$toolchain" > "$src/watch.log" 2>&1 || { tail -40 "$src/watch.log"; exit 1; }
mo="$src/modules/jpwatch/build/jpwatch.mo"
arm-none-eabi-size "$mo"
arm-none-eabi-nm -u "$mo" | awk '{print $NF}' | sort > "$src/imports"
awk '{print $2}' "$ml/modules/700D_115.sym" | sort > "$src/exports"
comm -23 "$src/imports" "$src/exports" > "$src/missing"
if test -s "$src/missing";then cat "$src/missing";exit 1;fi
cp "$mo" "$ml/modules/"
cmp "$ml/FILM/JSTREAM.MO" "$project/build/700D.115-s28/ML/FILM/JSTREAM.MO"
test -s "$ml/modules/700D_115.sym" && test -s "$ml/modules/lua.mo" && test -s build/zip/autoexec.bin || exit 1
(cd build/zip && find autoexec.bin ML -type f -print0 | sort -z | xargs -0 sha256sum) > "$src/payload.sha256"
test "$(wc -l < "$src/payload.sha256")" = 87
mkdir -p "$out"
cp -r "$ml" "$out/"
cp build/zip/autoexec.bin "$out/"
(cd "$out" && sha256sum --status -c "$src/payload.sha256")
if [[ "$out" == "$project/build/700D.115-s29a" ]]; then echo "$src" > "$work/s29a.path"; fi
sha256sum "$out/autoexec.bin"
