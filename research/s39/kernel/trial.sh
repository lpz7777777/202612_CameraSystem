#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
export READ_BITS=${1:-8}
export HERE="$(realpath research/s39/kernel)"
export BASE="$(realpath firmware/s39/kernel)"
d="$(realpath "${KERNEL_DIR:-private/organization/s39-tests/kernel}")/h$READ_BITS${STRIP:+-strip}"
mkdir -p "$d"
python3 - <<'PY' | bash -s -- "$d/jstream.merged"
from pathlib import Path
import os
s=(Path(os.environ['BASE'])/'build.sh').read_text()
s=s.replace('export S39_KERNEL=$(cd "$(dirname "$0")" && pwd -P)','export S39_KERNEL="$BASE"')
s=s.replace('python3 -B "$S39_KERNEL/jpeg.py";','python3 -B "$S39_KERNEL/jpeg.py"; python3 -B "$HERE/huff.py";')
print(s)
PY
bash firmware/s30/accel/link.sh "$d"
cp "$d"/../s28.elf "$d"/orig.elf
python3 -Bu "$HERE"/frame.py "$d" 3245 s28 > "$d/shot.log"
tail -3 "$d/shot.log"
