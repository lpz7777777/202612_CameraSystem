#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Outputs are ELF files, checksums, counters and logs. No images are written.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
d=${1:?usage: bash compare.sh NEW_WSL_RESULTS_DIRECTORY}
[[ ! -e $d ]] || { echo "Use a fresh directory" >&2; exit 1; }
mkdir -p -- "$d"
d=$(realpath "$d")
bash "$here/link.sh" "$d" --release
for n in 3158 3159 3160 3161 3162 3163 3164 3165; do
    python3 -B "$here/profile.py" "$d" "$n" s26 >"$d/s26-$n.log" & a=$!
    python3 -B "$here/profile.py" "$d" "$n" s27 >"$d/s27-$n.log" & b=$!
    ok=0
    wait "$a" || ok=1
    wait "$b" || ok=1
    ((ok == 0)) || exit 1
    echo "PASS S26/S27 IMG_$n"
done
python3 -B "$here/report.py" "$d" > "$d/measurements.json"
echo "Report: $d/measurements.json"
