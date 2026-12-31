#!/usr/bin/env bash
# Run inside WSL from the project root after sourcing ~/ml700d-work/env.sh.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
p=research/s30/style
scratch=$(mktemp -d "$p"/probe.XXXXXX)
export TMPDIR="$PWD/$scratch"
trap 'rm -f -- "$scratch/check.elf"; rmdir -- "$scratch"' EXIT
ml=$(cat "$HOME/ml700d-work/s30.path")/platform/700D.115/build
arm-none-eabi-gcc -mcpu=arm946e-s -marm -mfloat-abi=soft -O3 -ffreestanding \
    -fno-builtin -nostdlib -Wl,-Ttext=0x10000,-ejs_open -o "$scratch/check.elf" \
    "$ml"/lib_a-{memcpy-stub,memset,memccpy}.o "$ml"/{memcmp,strncpy}.o \
    "$p/fixed6.c" "$p/fast6.S" build/700D.115-s30/ML/FILM/JSTREAM.MO -lgcc
python.exe -B "$p/probe.py" prepare | python3 -B "$p/probe.py" "$scratch/check.elf"
