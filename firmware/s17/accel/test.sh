#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Offline only. The two inherited harnesses use the aliases s14/s15.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
cd "$here"/../../..
work=$(mktemp -d "$HOME/ml700d-work/check17.XXXXXXXX")
cleanup() {
    if [[ -d "$work" && $(realpath -- "$work") == "$HOME/ml700d-work"/check17.???????? ]]; then
        rm -rf -- "$work"
    fi
}
trap cleanup EXIT
ml="$(cat ~/ml700d-work/s16.path)/platform/700D.115/build"
gcc -fPIC -shared -O3 firmware/s15/jpeg/tests/count.c -o "$work/count.so"
echo "int raise(int n) { __builtin_trap(); }" > "$work/trap.c"
sed -e 's/void pv_bitmap(/void pv_bitmap720(/' -e 's/i<648/i<720/' -e 's/?647-i/?719-i/' firmware/s15/palette.c > "$work/jstream.palette.c"
arm-none-eabi-gcc -O2 -ffreestanding -fwrapv -mcpu=arm946e-s -marm -mfloat-abi=soft \
    -fno-common -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
    -c "$work/jstream.palette.c" -o "$work/jstream.palette"
# Reference: S16 with only the new choice of IJG DCT scales. No column
# windowing, new entropy optimizations or reduced block workspace.
python3 - "$here" "$work" <<'PY'
from pathlib import Path
import sys
here, work=map(Path,sys.argv[1:])
build=(here/"build.sh").read_text()
build=build.replace('export STUDIO_SCALE="$here"','export STUDIO_SCALE="$STUDIO_TEST_ONLY"')
build=build.replace(' js_detail_window)',')')
(work/"reference.sh").write_text(build)
tuner=(here/"tune.py").read_text().split("# This camera codec",1)[0]
i=tuner.index("/* Select the smallest set")
j=tuner.index("int js_detail_skip(",i)
(work/"tune.py").write_text(tuner[:i]+tuner[j:])
PY
export STUDIO_TEST_ONLY="$work"
sed -i 's|^here=.*|here="$STUDIO_TEST_HERE"|' "$work/reference.sh"
export STUDIO_TEST_HERE="$here"
bash "$work/reference.sh" "$work/base.o"
bash "$here/build.sh" "$work/s15.o"
for name in base s15; do
    arm-none-eabi-ld -r -T firmware/s13/codec.ld -o "$work/$name.merged" \
        "$work/$name.o" "$ml/jstream.color" "$work/jstream.palette"
done
cp "$ml/jstream.o" "$work/s14.merged"
for name in s14 base s15; do
    arm-none-eabi-gcc -march=armv5te -marm -mfloat-abi=soft -Os -ffreestanding \
        -fno-builtin -nostdlib -Wl,-Ttext=0x10000,-ejs_open -o "$work/$name.elf" \
        "$ml"/lib_a-{memcpy-stub,memset,memccpy}.o "$ml"/{memcmp,strncpy}.o "$work/trap.c" \
        "$work/$name.merged" -lgcc
done
python3 -B firmware/s16/accel/capability.py --candidate "$work/s15.merged"
if [[ -f build/700D.115-s17/ML/FILM/JSTREAM.MO ]]; then
    cmp "$work/s15.merged" build/700D.115-s17/ML/FILM/JSTREAM.MO
    echo 'PASS release module identical to test build'
fi
python3 -Bu "$here/scaled.py" "$work"
cd firmware/s15/jpeg
python3 -Bu tests/regression.py "$work"
python3 -Bu ../../s16/accel/detail.py "$work"
