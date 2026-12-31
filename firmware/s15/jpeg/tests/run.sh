#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
cd "$(dirname "$0")/.."
base=$(pwd -P)
tmp=$(mktemp -d "$base/.test-XXXXXXXX")
cleanup() {
    if [[ -d "$tmp" && $(realpath -- "$tmp") == "$base"/.test-???????? ]]; then
        rm -rf -- "$tmp"
    fi
}
trap cleanup EXIT
if [[ ${1:-} != --host-only ]]; then
    if [[ -f "$HOME/ml700d-work/s14.path" ]]; then
        ml=$(cat "$HOME/ml700d-work/s14.path")/platform/700D.115/build
    else
        ml="$base"
    fi
    if [[ -f "$ml/lib_a-memcpy-stub.o" ]]; then
        echo 'Using ML memory routines.'
        bridge=("$ml"/lib_a-{memcpy-stub,memset,memccpy}.o "$ml"/{memcmp,strncpy}.o)
    else
        echo 'Using bytewise test stubs. Counts differ from ML.'
        bridge=(../../s11/jpeg/tests/minic.c)
    fi
    gcc -fPIC -shared -O3 tests/count.c -o "$tmp/count.so"
    echo 'int raise(int n) { __builtin_trap(); }' > "$tmp/trap.c"
    if (( ${#bridge[@]} > 1 )); then bridge+=("$tmp/trap.c"); fi
    bash ../../s14/jpeg/build.sh "$tmp/s14.o"
    bash build.sh "$tmp/s15.o"
    for n in s14 s15; do
        arm-none-eabi-ld -r -T ../../s13/codec.ld -o "$tmp/$n.merged" "$tmp/$n.o"
        arm-none-eabi-gcc -march=armv5te -marm -mfloat-abi=soft -Os -ffreestanding \
            -fno-builtin -nostdlib -Wl,-Ttext=0x10000,-ejs_open -o "$tmp/$n.elf" \
            "${bridge[@]}" "$tmp/$n.merged" -lgcc
    done
    python3 -B tests/fdct.py "$tmp"
    python3 -B tests/regression.py "$tmp"
    python3 -B tests/perf.py "$tmp"
fi
bash build.sh "$tmp/libjs.so" --host
cd ../../..
gcc -std=gnu11 -O3 -fno-strict-aliasing -Wall -Wextra -Werror -include "$base/jstream.h" \
    -Ifirmware/s11/color -Ifirmware/s12/color tools/s11_full_test.c firmware/s15/color/color.c \
    -L"$tmp" -Wl,-rpath,'$ORIGIN' -ljs -o "$tmp/full"
mapfile -d '' -t photos < <(find private/camera/s11-originals/DCIM -name '*.JPG' -type f -print0 | LC_ALL=C sort -z)
"$tmp/full" "${photos[0]}"
