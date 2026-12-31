#!/usr/bin/env bash
# Standalone generation. All work is in a fresh source tree; never touch a card.
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
work="$HOME/ml700d-work"
os="$project/firmware/s28"
delta="$project/firmware/s29a"
track=s29b
version=S29.2
next="$project/firmware/s30"
if [[ ${1:-} == --s39 ]]; then track=s39; version=S39; shift; fi
if [[ ${1:-} == --s38a ]]; then track=s38a; version=S38.1; shift; fi
if [[ ${1:-} == --s38 ]]; then track=s38; version=S38; shift; fi
if [[ ${1:-} == --s37a ]]; then track=s37a; version=S37.1; shift; fi
if [[ ${1:-} == --s37 ]]; then track=s37; version=S37; shift; fi
if [[ ${1:-} == --s36a ]]; then track=s36a; version=S36.1; shift; fi
if [[ ${1:-} == --s36 ]]; then track=s36; version=S36; shift; fi
if [[ ${1:-} == --s35a ]]; then track=s35a; version=S35.1; shift; fi
if [[ ${1:-} == --s35 ]]; then track=s35; version=S35; shift; fi
if [[ ${1:-} == --s34 ]]; then track=s34; version=S34; shift; fi
if [[ ${1:-} == --s33 ]]; then track=s33; version=S33; shift; fi
if [[ ${1:-} == --s32 ]]; then track=s32; version=S32; shift; fi
if [[ ${1:-} == --s31 ]]; then track=s31; version=S31; shift; fi
if [[ ${1:-} == --s30b ]]; then track=s30b; version=S30.2; shift; fi
if [[ ${1:-} == --s30a ]]; then track=s30a; version=S30.1; shift; fi
if [[ ${1:-} == --s30 ]]; then track=s30; version=S30; shift; fi
layer=$track
if [[ $layer == s35a || $layer == s36 || $track == s36a || $track == s37 || $track == s37a || $track == s38 || $track == s38a || $track == s39 ]]; then layer=s35; fi
out="${1:-$project/build/700D.115-$track}"
out=$(realpath -m "$out")
if [[ $out == "$project"/build/700D.115-* && $out != "$project/build/700D.115-$track" ]]; then
    echo "Refusing cross-release output: $out" >&2
    exit 2
fi
if [[ -x "$work/env/usr/bin/arm-none-eabi-gcc" ]]; then
    export PATH="$work/env/usr/bin:$PATH"
    export PYTHONPATH="$work/env/usr/lib/python3/dist-packages:${PYTHONPATH:-}"
    export LD_LIBRARY_PATH="$work/env/usr/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"
fi
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-1797908400}
export PYTHONDONTWRITEBYTECODE=1 TZ=UTC
[[ $SOURCE_DATE_EPOCH =~ ^[0-9]+$ ]]
toolchain=$(dirname "$(command -v arm-none-eabi-gcc)")
archive="$project/vendor/magiclantern-ed3e7c0df.tar.gz"
echo "d1260b057240966c543e25409c1a704d670fe746934928702ffee21bcd2f6eb4  $archive" | sha256sum -c -
mkdir -p "$work"
src=$(mktemp -d "$work/$track.XXXXXXXX")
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
link="$project/firmware/link"
python3 -B "$link/apply.py"
python3 -B "$link/bank.py" "${STUDIO_BANK:-$project/firmware/s11/color/pack}"
if [[ $layer == s30* || $layer == s3[12345] ]]; then
    python3 -B "$next/apply.py"
    python3 -B "$next/io/apply.py"
    if [[ $layer == s30[ab] || $layer == s3[12345] ]]; then python3 -B "$next/remote/apply.py"; fi
    if [[ $layer == s30b || $layer == s3[12345] ]]; then python3 -B "$next/recover/apply.py"; fi
fi
if [[ $layer == s3[12345] ]]; then
    python3 -B "$project/firmware/s31/apply.py"
fi
mkdir -p platform/700D.115/build
obj="$src/platform/700D.115/build/jstream"
if [[ $layer == s30* || $layer == s3[12345] ]]; then
    engine="$next/accel"
    if [[ $layer == s3[12345] ]]; then engine="$project/firmware/s31/accel"; fi
    if [[ $layer == s3[2345] ]]; then
        python3 -B "$project/firmware/s32/apply.py"
        if [[ ${STUDIO32_PILOT:-0} != 1 ]]; then engine="$project/firmware/s32/accel"; fi
    fi
    if [[ $layer == s3[345] ]]; then
        [[ ${STUDIO32_PILOT:-0} == 0 ]]
        python3 -B "$project/firmware/s33/apply.py"
        if [[ ${STUDIO33_PILOT:-0} != 1 ]]; then engine="$project/firmware/s33/accel"; fi
    fi
    if [[ $layer == s3[45] ]]; then
        [[ ${STUDIO33_PILOT:-0} == 0 ]]
        python3 -B "$project/firmware/s34/apply.py"
        if [[ $layer == s35 ]]; then python3 -B "$project/firmware/s35/apply.py"; fi
    fi
    if [[ $track == s35a || $track == s36 || $track == s36a || $track == s37 || $track == s37a || $track == s38 || $track == s38a || $track == s39 ]]; then python3 -B "$project/firmware/s35a/apply.py"; fi
    if [[ $track == s36 || $track == s36a || $track == s37 || $track == s37a || $track == s38 || $track == s38a || $track == s39 ]]; then
        python3 -B "$project/firmware/s36/apply.py"
        engine="$project/firmware/s36/accel"
        python3 -B "$engine/apply.py"
    fi
    if [[ $track == s36a || $track == s37 || $track == s37a || $track == s38 || $track == s38a || $track == s39 ]]; then python3 -B "$project/firmware/s36a/apply.py"; fi
    if [[ $track == s37 || $track == s37a || $track == s38 || $track == s38a || $track == s39 ]]; then
        python3 -B "$project/firmware/s37/io/apply.py"
        python3 -B "$project/firmware/s37/apply.py"
        if [[ $track == s37a || $track == s38 || $track == s38a || $track == s39 ]]; then
            python3 -B "$project/firmware/s37a/apply.py"
            python3 -B "$project/firmware/s37a/io/apply.py"
            if [[ $track == s38 || $track == s38a || $track == s39 ]]; then
                python3 -B "$project/firmware/s38/apply.py"
                if [[ $track == s38a || $track == s39 ]]; then python3 -B "$project/firmware/s38a/apply.py"; fi
            fi
        fi
    fi
    if [[ $track == s39 ]]; then
        engine="$project/firmware/s39"
        python3 -B "$engine/apply.py"
        python3 -B "$engine/kernel/apply.py"
    fi
    bash "$engine/build.sh" "$obj.merged"
    python3 -B "$engine/seal.py" "$obj.merged"
    cp "$engine/lab_codec.h" "$src/src/lab_codec.h"
else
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
fi
cp "$obj.merged" "$obj.o"
cd platform/700D.115
if ! make -j6 CONFIG_QEMU=n VERSION="700D.115-$version" ARM_BINPATH="$toolchain" >"$src/make.log" 2>&1; then
    grep -E 'error:|Error |undefined reference' "$src/make.log" | head -30 || true
    tail -10 "$src/make.log"
    exit 1
fi
arm-none-eabi-size build/magiclantern
ml=build/zip/ML
mkdir -p "$ml/FILM/"{OUT,BACKUP}
language=link
if [[ $layer == s30* || $layer == s3[12345] ]]; then language=$track; fi
if [[ $layer == s30b || $layer == s3[12345] ]]; then language=s30a; fi
if [[ $layer == s3[12345] ]]; then language=s31; fi
python3 "$project/tools/pack_language.py" "$ml/data/zh_cn.bin" --mode "$language"
python3 -B "$os/pack_shelf.py" "$ml/data/shelf.dat"
cp "$project/firmware/s9/iris/dials.dat" "$ml/data/"
cp "$project/firmware/s8/DejaVu.txt" "$ml/fonts/"
cp "$project/firmware/assets/FusionPixel-OFL.txt" "$ml/fonts/OFL.txt"
cp "$project/firmware/assets/COPYING" "$ml/"
cp "$obj.o" "$ml/FILM/JSTREAM.MO"
cp -r "$project/firmware/s11/color/pack/." "$ml/FILM/"
cp "$src"/bank/*.BIN "$ml/FILM/"
cp "$project/firmware/s11/jpeg/IJG.txt" "$ml/FILM/ORIGINAL/IJG.TXT"
cp "$project/firmware/s10/experiments/looks.bin" "$ml/FILM/LIVE.BIN"
python3 -B "$os/lv_guides.py" "$ml/cropmks"
cat "$link/notice.txt" "$delta/notice.txt" "$os/READ.ME" > "$ml/FILM/READ.ME"
if [[ $layer == s30* || $layer == s3[12345] ]]; then
    cat "$next/notice.txt" "$ml/FILM/READ.ME" > "$src/notice"
    if [[ $layer == s30[ab] || $layer == s3[12345] ]]; then
        if [[ $layer == s30b || $layer == s3[12345] ]]; then
            cat "$next/recover/notice.txt" "$next/remote/notice.txt" "$src/notice" > "$ml/FILM/READ.ME"
        else
            cat "$next/remote/notice.txt" "$src/notice" > "$ml/FILM/READ.ME"
        fi
    else
        cp "$src/notice" "$ml/FILM/READ.ME"
    fi
fi
if [[ $layer == s3[12345] ]]; then
    cat "$project/firmware/s31/notice.txt" "$ml/FILM/READ.ME" > "$src/notice31"
    cp "$src/notice31" "$ml/FILM/READ.ME"
fi
if [[ $layer == s3[2345] ]]; then
    cat "$project/firmware/s32/notice.txt" "$ml/FILM/READ.ME" > "$src/notice32"
    cp "$src/notice32" "$ml/FILM/READ.ME"
    if [[ ${STUDIO32_PILOT:-0} == 1 && $out == "$project"/build/* ]]; then exit 3; fi
fi
if [[ $layer == s3[345] ]]; then
    if [[ ${STUDIO33_PILOT:-0} == 1 && $out == "$project"/build/* ]]; then exit 3; fi
    cat "$project/firmware/s33/notice.txt" "$ml/FILM/READ.ME" > "$src/notice33"
    cp "$src/notice33" "$ml/FILM/READ.ME"
fi
if [[ $layer == s3[345] ]]; then
    python3 -B "$project/firmware/s33/heap/interwork.py" "$src"
fi
if [[ $layer == s3[45] ]]; then
    cat "$project/firmware/s34/notice.txt" "$ml/FILM/READ.ME" > "$src/notice34"
    cp "$src/notice34" "$ml/FILM/READ.ME"
fi
if [[ $layer == s35 ]]; then
    cat "$project/firmware/s35/notice.txt" "$ml/FILM/READ.ME" > "$src/notice35"
    cp "$src/notice35" "$ml/FILM/READ.ME"
fi
if [[ $track == s35a || $track == s36 || $track == s36a || $track == s37 || $track == s37a || $track == s38 || $track == s38a || $track == s39 ]]; then
    cat "$project/firmware/s35a/notice.txt" "$ml/FILM/READ.ME" > "$src/notice35a"
    cp "$src/notice35a" "$ml/FILM/READ.ME"
fi
if [[ $track == s36 || $track == s36a || $track == s37 || $track == s37a || $track == s38 || $track == s38a || $track == s39 ]]; then
    cat "$project/firmware/s36/notice.txt" "$ml/FILM/READ.ME" > "$src/notice36"
    cp "$src/notice36" "$ml/FILM/READ.ME"
fi
if [[ $track == s36a || $track == s37 || $track == s37a || $track == s38 || $track == s38a || $track == s39 ]]; then
    cat "$project/firmware/s36a/notice.txt" "$ml/FILM/READ.ME" > "$src/notice36a"
    cp "$src/notice36a" "$ml/FILM/READ.ME"
fi
if [[ $track == s37 || $track == s37a || $track == s38 || $track == s38a || $track == s39 ]]; then
    cat "$project/firmware/s37/notice.txt" "$ml/FILM/READ.ME" > "$src/notice37"
    cp "$src/notice37" "$ml/FILM/READ.ME"
fi
if [[ $track == s37a || $track == s38 || $track == s38a || $track == s39 ]]; then
    cat "$project/firmware/s37a/notice.txt" "$ml/FILM/READ.ME" > "$src/notice37a"
    cp "$src/notice37a" "$ml/FILM/READ.ME"
fi
if [[ $track == s38 || $track == s38a || $track == s39 ]]; then
    cat "$project/firmware/s38/notice.txt" "$ml/FILM/READ.ME" > "$src/notice38"
    cp "$src/notice38" "$ml/FILM/READ.ME"
fi
if [[ $track == s38a || $track == s39 ]]; then
    cat "$project/firmware/s38a/notice.txt" "$ml/FILM/READ.ME" > "$src/notice38a"
    cp "$src/notice38a" "$ml/FILM/READ.ME"
fi
if [[ $track == s39 ]]; then
    cat "$project/firmware/s39/notice.txt" "$ml/FILM/READ.ME" > "$src/notice39"
    cp "$src/notice39" "$ml/FILM/READ.ME"
fi
cp -r "$delta/jpwatch" "$src/modules/"
make -C "$src/modules/jpwatch" -j2 ARM_BINPATH="$toolchain" > "$src/watch.log" 2>&1 || { tail -40 "$src/watch.log"; exit 1; }
mo="$src/modules/jpwatch/build/jpwatch.mo"
arm-none-eabi-size "$mo"
arm-none-eabi-nm -u "$mo" | awk '{print $NF}' | sort > "$src/imports"
awk '{print $2}' "$ml/modules/700D_115.sym" | sort > "$src/exports"
comm -23 "$src/imports" "$src/exports" > "$src/missing"
if test -s "$src/missing";then cat "$src/missing";exit 1;fi
cp "$mo" "$ml/modules/"
if [[ $track == s29b ]]; then cmp "$ml/FILM/JSTREAM.MO" "$project/build/700D.115-s28/ML/FILM/JSTREAM.MO"; fi
test -s "$ml/modules/700D_115.sym" && test -s "$ml/modules/lua.mo" && test -s build/zip/autoexec.bin || exit 1
(cd build/zip && find autoexec.bin ML -type f -print0 | sort -z | xargs -0 sha256sum) > "$src/payload.sha256"
test "$(wc -l < "$src/payload.sha256")" = 87
mkdir -p "$out"
cp -r "$ml" "$out/"
cp build/zip/autoexec.bin "$out/"
(cd "$out" && sha256sum --status -c "$src/payload.sha256")
if [[ "$out" == "$project/build/700D.115-$track" ]]; then
    echo "$src" > "$work/$track.path"
    if [[ $layer == s30* || $layer == s3[12345] ]]; then cp "$src/payload.sha256" "$out.sha256"; fi
else
    cp "$src/payload.sha256" "$out.sha256"
fi
sha256sum "$out/autoexec.bin"
