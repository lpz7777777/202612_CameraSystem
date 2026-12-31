#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Isolate only the colour stage. The same S27 JPEG object is linked twice.
set -euo pipefail
cd "$(dirname "$0")/../../.."
exp=firmware/s28/color
tmp=$(mktemp -d)
dst=${1:?specify a fresh output directory}
mkdir -p "$dst"
trap 'python3 -B -c "import shutil,sys;shutil.rmtree(sys.argv[1])" "$tmp"' EXIT
export PYTHONDONTWRITEBYTECODE=1
# link.sh supplies the frozen S27 baseline, C block counter and stubs.
bash firmware/s27/accel/link.sh "$tmp" --calibrated
cmp "$tmp/s21.o" build/700D.115-s27/ML/FILM/JSTREAM.MO
mv "$tmp/s21.elf" "$tmp/ref.elf"
mv "$tmp/jstream.color.c" "$tmp/ref.c"
python3 -B firmware/s21/accel/prepare_color.py "$tmp/jstream.o"
python3 -B "$exp/generate.py" "$tmp/jstream.color.c"
arm-none-eabi-gcc -O2 -ffreestanding -fno-strict-aliasing -fwrapv -mcpu=arm946e-s -marm -mfloat-abi=soft -fno-common -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
    -I firmware/s11/color -I firmware/s12/color -c "$tmp/jstream.color.c" -o "$tmp/color.o"
arm-none-eabi-ld -r -T firmware/s13/codec.ld -o "$tmp/new.o" "$tmp/jstream.o" "$tmp/color.o"
ml=$(cat ~/ml700d-work/s26.path)/platform/700D.115/build
arm-none-eabi-gcc -march=armv5te -marm -mfloat-abi=soft -Os -ffreestanding \
    -fno-builtin -nostdlib -Wl,-Ttext=0x10000,-ejs_open -o "$tmp/new.elf" \
    "$ml"/lib_a-{memcpy-stub,memset,memccpy}.o "$ml"/{memcmp,strncpy}.o "$tmp/trap.c" "$tmp/new.o" -lgcc
arm-none-eabi-size "$tmp/ref.elf" "$tmp/new.elf"
run() {
    local n=$1
    python3 -B "$exp/paired.py" "$tmp" "$n" >"$dst/pair-$n.log" 2>&1 || {
        tail -10 "$dst/pair-$n.log";return 1;
    }
    cp "$tmp/ref-$n.json" "$tmp/new-$n.json" "$dst/"
    echo "PASS $n"
}
shift
if test "$#" -eq 0; then set -- 3163 3164 3165 3166 3167 3168 3169 3170 3171; fi
pids=()
rc=0
for n; do
    run "$n" & pids+=("$!")
    if (( ${#pids[@]} >= ${JOBS:-2} )); then
        wait "${pids[0]}" || rc=1
        pids=("${pids[@]:1}")
    fi
done
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
exit "$rc"
