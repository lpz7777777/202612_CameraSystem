#!/usr/bin/env bash
set -euo pipefail
d=$(realpath private/organization/s36-tests/grade)/dark
r=research/s36/grade
bash "$r/build-prototype.sh" dark
cp "$d"/../trial/orig-*.json "$d"
gcc -std=c11 -O3 -shared -fPIC "$r/count.c" -o "$d/counter.so"
export d r
printf '%s\n' 3200 3163 3171 | xargs -n1 -P 3 bash -ec '
python3 -Bu "$r/compare.py" "$d" "$1" s28 > "$d/s28-$1.log"
tail -2 "$d/s28-$1.log"
' _
python3 -B "$r/audit.py" "$d" > "$d/audit.json"
