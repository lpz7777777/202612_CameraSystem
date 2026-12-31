#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
cd "$here/../../.."
tmp=$1
ml=$(cat "$HOME/ml700d-work/s24.path")/platform/700D.115/build
gcc -fPIC -shared -O3 -x c - -o "$tmp/count.so" <<'C'
#include <stdint.h>
void count(void *uc, uint64_t address, uint32_t bytes, uint64_t *totals)
{
    (void)uc;
    if (address >= 0x10000 && address < 0x80000)
        totals[address >> 2] += bytes / 4;
}
C
echo 'int raise(int n) { __builtin_trap(); }' > "$tmp/trap.c"
bridge=("$ml"/lib_a-{memcpy-stub,memset,memccpy}.o "$ml"/{memcmp,strncpy}.o "$tmp/trap.c")
link(){
    arm-none-eabi-gcc -march=armv5te -marm -mfloat-abi=soft -Os -ffreestanding \
        -fno-builtin -nostdlib -Wl,-Ttext=0x10000,-ejs_open -o "$tmp/$1.elf" \
        "${bridge[@]}" "$2" -lgcc
}
# Keep s20/s21.elf aliases for the S21 synthetic test fixture. Actual
# objects for the paired run are the S24 and S25 releases.
cmp "$ml/jstream.o" build/700D.115-s24/ML/FILM/JSTREAM.MO
link s24 build/700D.115-s24/ML/FILM/JSTREAM.MO
cp "$tmp/s24.elf" "$tmp/s20.elf"
if [[ ${2:-} == --release ]]; then
    sha256sum build/700D.115-s{24,25}/ML/FILM/JSTREAM.MO > "$tmp/modules.sha256"
    link s25 build/700D.115-s25/ML/FILM/JSTREAM.MO
    cp "$tmp/s25.elf" "$tmp/s21.elf"
    exit 0
fi
if [[ ${2:-} == --old ]];then exit 0; fi
bash "$here/build.sh" "$tmp/jstream.o"
if [[ ${2:-} == --calibrated ]]; then
    python3 -B "$here/../color/generate.py" "$tmp/jstream.color.c"
elif [[ ${2:-} == --codec-only ]]; then
    python3 -B "$here/../../s21/experiment/calibrate.py" "$tmp/jstream.color.c"
fi
arm-none-eabi-gcc -O2 -ffreestanding -fno-strict-aliasing -fwrapv -mcpu=arm946e-s -marm -mfloat-abi=soft -fno-common -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
    -I firmware/s11/color -I firmware/s12/color -c "$tmp/jstream.color.c" -o "$tmp/color.o"
arm-none-eabi-ld -r -T firmware/s13/codec.ld -o "$tmp/s21.o" "$tmp/jstream.o" "$tmp/color.o"
arm-none-eabi-size "$tmp/s21.o"
link s25 "$tmp/s21.o"
cp "$tmp/s25.elf" "$tmp/s21.elf"
sha256sum "$tmp/s21.o"
