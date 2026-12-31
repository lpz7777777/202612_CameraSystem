#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Run offline only, on the private read-only field archive.
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PYTHONDONTWRITEBYTECODE=1
r=private/organization/s23-field/card
exp=firmware/s24/experiment
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/{check,check.c,js.so,js.color.c,refined.c,image-replayed.jpg}; rmdir "$tmp"' EXIT
bash firmware/s21/accel/build.sh "$tmp/js.so" --host
python3 -B firmware/s21/experiment/calibrate.py "$tmp/js.color.c"
cmp "$r/ML/FILM/06.BIN" firmware/s11/color/pack/06.BIN
for n in 128 64 32 16; do
    python3 -B "$exp/refine.py" "$tmp" "$n"
    gcc -std=gnu99 -O2 -fwrapv -fno-strict-aliasing -I firmware/s15/jpeg -I firmware/s11/color -I firmware/s12/color \
        "$tmp/check.c" "$tmp/refined.c" "$tmp/js.so" -o "$tmp/check"
    for id in 3141 3142 3143 3144; do
        echo "subtile=$n number=$id"
        "$tmp/check" "$r/ML/FILM/BACKUP/100CANON/IMG_$id.JPG" "$r/ML/FILM/06.BIN" 6 "$tmp/image"
        cmp "$tmp/image-replayed.jpg" "$r/DCIM/100CANON/IMG_$id.JPG"
        echo "PASS $(sha256sum "$tmp/image-replayed.jpg" | cut -d' ' -f1)"
    done
done
