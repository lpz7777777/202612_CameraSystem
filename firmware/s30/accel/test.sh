#!/usr/bin/env bash
# S30 is named s28.elf for the archived harness. old.elf is the S29.2 baseline.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
export JOBS=${JOBS:-4}
here=$(cd "$(dirname "$0")" && pwd -P)
h=$(realpath "$here/../../s28/accel")
d=${1:?usage: bash test.sh NEW_WSL_RESULTS_DIR}
mkdir "$d"
d=$(realpath "$d")
bash "$here/build.sh" "$d/jstream.merged"
python3 -B "$here/seal.py" "$d/jstream.merged"
bash "$here/link.sh" "$d"
for check in blocks bounds jpeg films; do
    python3 -B "$h/$check.py" "$d" | tee "$d/$check.log"
done
python3 -B "$here/proof.py" "$d"
export d h
printf '%s\n' {3163..3171} | xargs -n1 -P "$JOBS" bash -ec '
    for key in old s28; do
        python3 -B "$h/profile.py" "$d" "$1" "$key" >"$d/$key-$1.log"
    done
    echo "PASS S29.2/S30 IMG_$1"
' _
python3 -B "$here/report.py" "$d" >"$d/measurements.json"
cmp "$here/measurements.json" "$d/measurements.json"
python3 -B "$here/field.py" "$d" | tee "$d/field.log"
cmp "$here/field.json" "$d/field.json"
echo "PASS full S30 codec comparison"
