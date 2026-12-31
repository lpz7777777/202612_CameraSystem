#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Apply only within a fresh S18 IJG scratch tree; emit the matching colour
# translation unit beside the object requested by tools/build.sh.
set -euo pipefail
export S21_ACCEL=$(cd "$(dirname "$0")" && pwd -P)
python3 -B "$S21_ACCEL/prepare_color.py" "$(realpath -m -- "$1")"
python3 - "$S21_ACCEL/../../s18/accel/build.sh" <<'PY' | bash -s -- "$@"
from pathlib import Path
import sys
src=Path(sys.argv[1]).read_text()
def replace(a,b):
    global src
    if src.count(a)!=1: raise ValueError(a)
    src=src.replace(a,b)
replace('here=$(cd "$(dirname "$0")" && pwd -P)','here="$S21_ACCEL"')
replace('python3 "$STUDIO_SCALE/tune.py";','python3 "$STUDIO_SCALE/tune.py"; python3 "$S21_ACCEL/tune.py";')
print(src)
PY
