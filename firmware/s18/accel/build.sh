#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Apply the S15, S16 and S17 tuners in the S15 temporary IJG build only.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
export STUDIO_JPEG="$here/../../s15/jpeg"
export STUDIO_ACCEL="$here/../../s16/accel"
export STUDIO_SCALE="$here/../../s17/accel"
python3 - "$STUDIO_JPEG/build.sh" <<'PY' | bash -s -- "$@"
from pathlib import Path
import sys
src = Path(sys.argv[1]).read_text()
def edit(a,b):
    global src
    if src.count(a)!=1:
        raise RuntimeError("Unexpected S15 JPEG build: "+a)
    src=src.replace(a,b)
edit('base=$(cd "$(dirname "$0")" && pwd -P)','base="$STUDIO_JPEG"')
edit('python3 "$base/tune.py";',
     'python3 "$base/tune.py"; python3 "$STUDIO_ACCEL/tune.py"; python3 "$STUDIO_SCALE/tune.py";')
edit('files+=(convert.S fdct.S)','files+=(convert.S fdct.S quant16.S)')
# Retain development and EXIF thumbnail I/O, discard all viewer entry points.
edit('public+=(js_screen)',':')
edit('js_open js_preview_open js_thumbnail_read','js_open js_thumbnail_read')
print(src)
PY
