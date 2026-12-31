#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -eu
cd "$(dirname "$0")/../../.."
out="$PWD/private/organization/s38-tests/decode"
opts=()
if [ "${1:-}" = trial_a ]; then
    opts=(-DTRIAL_A -mthumb-interwork)
    out="$out/trial_a"
fi
j="$PWD/private/organization/s37-tests/decode/jpeg-10"
mkdir -p "$out"
export TMPDIR="$out"
test -f "$j/.libs/libjpeg.a" || { echo 'Build the S37 decode reference first' >&2; exit 1; }
gcc -std=c11 -Wall -Werror -O2 -I "$j" research/s38/decode/encode_reference.c "$j/.libs/libjpeg.a" -lm -o "$out/reference"
arm-none-eabi-gcc "${opts[@]}" -Os -mcpu=arm946e-s -marm -std=gnu11 -Wall -Werror \
    -Wno-unused-function -ffreestanding -nostdlib \
    -Wl,-Ttext=0x200000,-e,drive,-Map="$out/trial.map" \
    -Wl,--defsym=get_us_clock=0x220000,--defsym=msleep=0x220004 \
    -Wl,--defsym=__mem_malloc=0x220008,--defsym=memcpy=0x22000c,--defsym=memset=0x220010 \
    research/s38/decode/trial_arm.c -lgcc -o "$out/trial.elf"
arm-none-eabi-objcopy -O binary "$out/trial.elf" "$out/trial.bin"
arm-none-eabi-nm "$out/trial.elf" > "$out/trial.nm"
