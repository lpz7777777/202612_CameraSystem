#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Apply only to the temporary, hash-checked IJG tree.
set -euo pipefail
export S27_ACCEL=$(cd "$(dirname "$0")" && pwd -P)
export S21_ACCEL="$S27_ACCEL/../../s21/accel"
python3 -B "$S21_ACCEL/prepare_color.py" "$(realpath -m -- "$1")"
python3 - "$S27_ACCEL/../../s18/accel/build.sh" <<'PY' | bash -s -- "$@"
from pathlib import Path
import sys
s=Path(sys.argv[1]).read_text()
for a,b in [
    ('here=$(cd "$(dirname "$0")" && pwd -P)','here="$S21_ACCEL"'),
    ('python3 "$STUDIO_SCALE/tune.py";','python3 "$STUDIO_SCALE/tune.py"; python3 "$S21_ACCEL/tune.py"; python3 -B "$S27_ACCEL/tune.py"; if [[ -f "$S27_ACCEL/../memory/split.py" ]]; then python3 "$S27_ACCEL/../memory/split.py"; fi;'),
    ('files+=(convert.S fdct.S quant16.S)','files+=(convert27.S fdct26.S idct26.S unpack26.S)'),
    ("edit('public+=(js_screen)',':')", """edit('public+=(js_screen)',"if grep -q 'int js_open_pair' jstream.c; then public+=(js_open_pair); fi")""")]:
    if s.count(a)!=1: raise RuntimeError(a)
    s=s.replace(a,b)
print(s)
PY
