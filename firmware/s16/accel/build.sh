#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Use the same pinned IJG, build flags and object exports as S15a. The
# supplementary tuner runs exclusively in the disposable codec tree.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
export STUDIO_ACCEL="$here"
export STUDIO_JPEG="$here/../../s15/jpeg"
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
edit('python3 "$base/tune.py";','python3 "$base/tune.py"; python3 "$STUDIO_ACCEL/tune.py";')
edit('files+=(convert.S fdct.S)','files+=(convert.S fdct.S quant16.S)')
edit('public+=(js_screen)','public+=(js_screen js_detail_open js_detail_skip js_tile_open)')
print(src)
PY
