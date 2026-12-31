#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
base=$(cd "$(dirname "$0")" && pwd -P)
cd "$base/../../s15/jpeg"
tmp=$(mktemp -d "$HOME/ml700d-work/s16codec.XXXXXXXX")
cleanup() {
    if [[ -d "$tmp" && $(realpath -- "$tmp") == "$HOME/ml700d-work"/s16codec.???????? ]]; then
        rm -rf -- "$tmp"
    fi
}
trap cleanup EXIT
ml=$(cat "$HOME/ml700d-work/s15a.path")/platform/700D.115/build
gcc -fPIC -shared -O3 tests/count.c -o "$tmp/count.so"
echo 'int raise(int n) { __builtin_trap(); }' > "$tmp/trap.c"
bridge=("$ml"/lib_a-{memcpy-stub,memset,memccpy}.o "$ml"/{memcmp,strncpy}.o "$tmp/trap.c")
# The S15 regression harness hardcodes the labels s14 (old) and s15
# (new). Keep that harness unchanged, changing only its test input files.
echo "S15 reference harness labels s14 = S15a and s15 = S16"
bash build.sh "$tmp/s14.o"
bash "$base/build.sh" "$tmp/s15.o"
for n in s14 s15; do
    arm-none-eabi-ld -r -T ../../s13/codec.ld -o "$tmp/$n.merged" "$tmp/$n.o" "$ml/jstream.color" "$ml/jstream.palette"
    arm-none-eabi-size "$tmp/$n.merged"
    sha256sum "$tmp/$n.merged"
    arm-none-eabi-gcc -march=armv5te -marm -mfloat-abi=soft -Os -ffreestanding \
        -fno-builtin -nostdlib -Wl,-Ttext=0x10000,-ejs_open -o "$tmp/$n.elf" \
        "${bridge[@]}" "$tmp/$n.merged" -lgcc
done
cmp "$tmp/s14.merged" "$ml/jstream.o"
python3 -B "$base/capability.py" --candidate "$tmp/s15.merged"
python3 -B "$base/detail.py" "$tmp"
python3 -B tests/regression.py "$tmp"
export STUDIO_TEST_JPEG="$PWD/../../../private/backups/before-s15a-20261221-034821/ML/FILM/BACKUP/100CANON/IMG_3089.JPG"
python3 -B tests/perf.py "$tmp"
if [[ -f ../../../build/700D.115-s16/ML/FILM/JSTREAM.MO ]]; then
    cmp "$tmp/s15.merged" ../../../build/700D.115-s16/ML/FILM/JSTREAM.MO
    echo 'PASS release JSTREAM.MO byte-identical to test module'
fi
