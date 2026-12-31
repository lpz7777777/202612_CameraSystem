#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
dir=$(cd "$(dirname "$0")" && pwd -P)
obj=$1
mkdir -p "$obj.parts"
bash "$dir/kernel/build.sh" "$obj.parts/jstream.merged"
python3 -B "$dir/kernel/seal.py" "$obj.parts/jstream.merged"
arm-none-eabi-gcc -O2 -ffreestanding -fno-strict-aliasing -fwrapv \
    -mcpu=arm946e-s -marm -mfloat-abi=soft -fno-common -fno-stack-protector \
    -fno-unwind-tables -fno-asynchronous-unwind-tables \
    -c "$dir/band.c" -o "$obj.band"
arm-none-eabi-ld -r -T "$dir/../s13/codec.ld" -o "$obj" "$obj.parts/jstream.merged" "$obj.band"
arm-none-eabi-size "$obj"
arm-none-eabi-nm -u "$obj"
sha256sum "$obj"
