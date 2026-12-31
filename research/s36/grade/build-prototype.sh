#!/usr/bin/env bash
set -euo pipefail
D=$(realpath private/organization/s36-tests/grade)
out="$D/trial"
if [[ "$*" == dark ]]; then out="$D/dark"; fi
mkdir -p "$out"
r=research/s36/grade
python3 -B "$r/prototype.py" "$D/jstream.color.c" "$out/trial.c" "$@"
arm-none-eabi-gcc -O2 -ffreestanding -fno-strict-aliasing -fwrapv \
    -mcpu=arm946e-s -marm -mfloat-abi=soft -fno-common -fno-stack-protector \
    -fno-unwind-tables -fno-asynchronous-unwind-tables \
    -I firmware/s11/color -I firmware/s12/color \
    -c "$out/trial.c" -o "$out/trial.color"
arm-none-eabi-ld -r -T firmware/s13/codec.ld -o "$out/jstream.merged" "$D/jstream.o" "$out/trial.color"
arm-none-eabi-size "$out/jstream.merged"
bash firmware/s30/accel/link.sh "$out"
cp "$D/s28.elf" "$out/orig.elf"
arm-none-eabi-objdump -d "$out/s28.elf" > "$out/trial.lst"
