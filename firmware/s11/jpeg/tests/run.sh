#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
cd "$(dirname "$0")/.."
base=$(pwd -P)
temp=$(mktemp -d "$base/.test-XXXXXXXX")
cleanup() {
    if [[ -d "$temp" && $(realpath -- "$temp") == "$base"/.test-???????? ]]; then
        rm -rf -- "$temp"
    fi
}
trap cleanup EXIT
bash build.sh "$temp/host.so" --host
bash build.sh "$temp/arm.o"
arm-none-eabi-gcc -march=armv5te -marm -mfloat-abi=soft -Os -ffreestanding \
    -fno-builtin -nostdlib -Wl,-Ttext=0x10000,-ejs_open -o "$temp/arm.elf" \
    tests/minic.c "$temp/arm.o" -lgcc
python3 -B -X faulthandler tests/test.py "$temp/host.so" "$temp/arm.elf"
