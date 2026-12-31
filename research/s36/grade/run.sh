#!/usr/bin/env bash
set -euo pipefail
d=$(realpath private/organization/s36-tests/grade)
r=research/s36/grade
g++ -O3 -std=c++17 -shared -fPIC "$r/probe.cc" -o "$d/probe.so"
export d r
printf '%s\n' 3200 3163 3171 | xargs -n1 -P 3 bash -ec '
    python3 -Bu "$r/probe.py" "$d" "$1" > "$d/probe-$1.log"
    cat "$d/probe-$1.log"
' _
python3 -B "$r/report.py" "$d" > "$d/cache.json"
cmp "$d/cache.json" "$r/cache.json"
