#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Dynamic injection is restricted to the temporary, hash-checked IJG tree.
# S24 unmodified codec remains available for differential tests.
set -euo pipefail
export S25_ACCEL=$(cd "$(dirname "$0")" && pwd -P)
export S21_ACCEL="$S25_ACCEL/../../s21/accel"
python3 -B "$S21_ACCEL/prepare_color.py" "$(realpath -m -- "$1")"
python3 - "$S25_ACCEL/../../s18/accel/build.sh" <<'PY' | bash -s -- "$@"
from pathlib import Path
import sys
s=Path(sys.argv[1]).read_text()
for a,b in [
    ('here=$(cd "$(dirname "$0")" && pwd -P)','here="$S21_ACCEL"'),
    ('python3 "$STUDIO_SCALE/tune.py";','python3 "$STUDIO_SCALE/tune.py"; python3 "$S21_ACCEL/tune.py"; python3 "$S25_ACCEL/tune.py";'),
    ('files+=(convert.S fdct.S quant16.S)','files+=(convert.S fdct25.S quant16.S idct25.S)')]:
    if s.count(a)!=1: raise RuntimeError(a)
    s=s.replace(a,b)
print(s)
PY
