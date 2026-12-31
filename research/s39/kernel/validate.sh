#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# From the repository root, after sourcing ~/ml700d-work/env.sh.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
d=$(realpath -m "${1:?choose a fresh output path}")
mkdir "$d"
k=firmware/s39/kernel
t=research/s39/kernel
cp build/700D.115-s38a/ML/FILM/JSTREAM.MO "$d/jstream.merged"
python3 -B firmware/s36/accel/seal.py "$d/jstream.merged"
bash firmware/s30/accel/link.sh "$d"
cp "$d/s28.elf" "$d/orig.elf"
bash "$k/build.sh" "$d/jstream.merged"
python3 -B "$k/seal.py" "$d/jstream.merged"
bash firmware/s30/accel/link.sh "$d"
for x in s36/accel/idct_stress s32/accel/halo s31/accel/wide s36/accel/tails s36/accel/variants s31/accel/endpoints s28/accel/blocks s28/accel/bounds s28/accel/jpeg; do
    python3 -Bu "firmware/$x.py" "$d" | tee "$d/${x##*/}.log"
done
for n in 3245 3243 3241 3163; do
    for key in orig s28; do
        python3 -Bu "$t/frame.py" "$d" "$n" "$key" | tee "$d/$key-$n.log"
    done
done
python3 -Bu "$t/split.py" "$d" 3243 | tee "$d/split-3243.log"
