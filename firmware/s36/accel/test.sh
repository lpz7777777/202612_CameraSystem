#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Run from project root. Create a new WSL directory for every run.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 JOBS=${JOBS:-4}
f=firmware/s36/accel
old=firmware/s33/accel
base=firmware/s30/accel
h=firmware/s28/accel
parent=${1:?pass an unused path for the test directory}
mkdir "$parent"
d=$(realpath "$parent")
bash "$old/build.sh" "$d/jstream.merged"
python3 -B "$old/seal.py" "$d/jstream.merged"
cmp build/700D.115-s33/ML/FILM/JSTREAM.MO "$d/jstream.merged"
bash "$base/link.sh" "$d"
cp "$d/s28.elf" "$d/orig.elf"
bash "$f/build.sh" "$d/jstream.merged"
python3 -B "$f/seal.py" "$d/jstream.merged"
bash "$base/link.sh" "$d"
sha256sum build/700D.115-s33/ML/FILM/JSTREAM.MO >> "$d/modules.sha256"
for check in jpeg films blocks bounds; do
    python3 -B "$h/$check.py" "$d" | tee "$d/test-$check.log"
done
python3 -B "firmware/s31/accel/wide.py" "$d"
python3 -B "firmware/s31/accel/endpoints.py" "$d"
python3 -B "firmware/s32/accel/halo.py" "$d"
python3 -B "$f/tails.py" "$d"
python3 -B "$f/variants.py" "$d"
python3 -B "$f/idct_stress.py" "$d"
python3 -B "$old/entropy_stress.py" "$d"
python3 -B "$f/frame3200.py" "$d/jstream.merged" > "$d/frame3200.json"
cmp "$f/frame3200.json" "$d/frame3200.json"
export d h
seq 3163 3171 | xargs -n1 -P "$JOBS" bash -ec '
    for key in orig s28; do
        python3 -B "$h/profile.py" "$d" "$1" "$key" >"$d/$key-$1.log"
    done
    echo PASS S33/S36 "$1"
' _
python3 -B "$f/report.py" "$d" > "$d/measurements.json"
cmp "$f/measurements.json" "$d/measurements.json"
echo 'PASS S33/S36 paired profiles and full segmented replay'
