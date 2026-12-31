#!/usr/bin/env bash
set -euo pipefail
d=$(realpath private/organization/s36-tests/grade/trial)
r=research/s36/grade
gcc -std=c11 -O3 -shared -fPIC "$r/count.c" -o "$d/counter.so"
export d r
printf '%s\n' 3200 3163 3171 | xargs -n1 -P 3 bash -ec '
for key in s28 orig; do
    python3 -Bu "$r/compare.py" "$d" "$1" "$key" > "$d/$key-$1.log"
    tail -2 "$d/$key-$1.log"
done
' _
