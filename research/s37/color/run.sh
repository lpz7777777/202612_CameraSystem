#!/usr/bin/env bash
set -euo pipefail
source ~/ml700d-work/env.sh
r=research/s37/color
base=research/s36/grade
D=$(realpath private/organization/s36-tests/grade)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
for key in vertex adjacent; do
    out="$tmp/$key"
    mkdir -p "$out"
    python3 -B "$r/prototype.py" "$D/jstream.color.c" "$out/trial.c" "$key"
    arm-none-eabi-gcc -O2 -ffreestanding -fno-strict-aliasing -fwrapv \
       -mcpu=arm946e-s -marm -mfloat-abi=soft -fno-common -fno-stack-protector \
       -fno-unwind-tables -fno-asynchronous-unwind-tables \
       -I firmware/s11/color -I firmware/s12/color \
       -c "$out/trial.c" -o "$out/trial.color"
    arm-none-eabi-ld -r -T firmware/s13/codec.ld -o "$out/jstream.merged" "$D/jstream.o" "$out/trial.color"
    arm-none-eabi-size "$out/jstream.merged"
    bash firmware/s30/accel/link.sh "$out"
    gcc -std=c11 -O3 -shared -fPIC "$base/count.c" -o "$out/counter.so"
done
export tmp base
printf '%s\n' "vertex 3163" "vertex 3200" "vertex 3171" "adjacent 3163" "adjacent 3200" "adjacent 3171" |
xargs -n2 -P 6 bash -ec '
    python3 -Bu "$base/compare.py" "$tmp/$1" "$2" s28
' _
python3 -B "$r/audit.py" "$tmp" > "$tmp/results.json"
cp "$tmp/results.json" "$r/results.json"
