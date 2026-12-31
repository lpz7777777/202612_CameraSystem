#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Apply the S15, S16 and S17 tuners in the S15 temporary IJG build only.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
export STUDIO_JPEG="$here/../../s15/jpeg"
export STUDIO_ACCEL="$here/../../s16/accel"
export STUDIO_SCALE="$here"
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
edit('public+=(js_screen)','public+=(js_screen js_detail_open js_detail_skip js_tile_open js_scaled_open js_detail_window)')
# IJG v10 uses 2x2 Y + 4x2 chroma for 1/4 on 4:2:2 and 4x4 Y +
# 8x4 chroma for 1/2. Include the square transforms for 4:2:0 and 4:4:4.
edit(r'2 << 8\) \+ [12]',r'2 << 8\) \+ [12]|4 << 8\) \+ [24]|8 << 8\) \+ 4')
print(src)
PY
