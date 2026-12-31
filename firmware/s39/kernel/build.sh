#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Reproduce the S28 module, replacing the temporary JPEG kernels before
# assembly. Keep the S28 source tree and its original seal untouched.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
export S39_KERNEL=$(cd "$(dirname "$0")" && pwd -P)
export S36_ACCEL=$(realpath "$S39_KERNEL/../../s36/accel")
export S33_ACCEL=$(realpath "$S36_ACCEL/../../s33/accel")
export S32_ACCEL=$(realpath "$S33_ACCEL/../../s32/accel")
export S31_ACCEL=$(realpath "$S32_ACCEL/../../s31/accel")
export S30_ACCEL=$(realpath "$S31_ACCEL/../../s30/accel")
export S28_ACCEL=$(realpath "$S30_ACCEL/../../s28/accel")
obj=$(realpath -m "${1:?output jstream.merged path}")
base=${obj%.merged}
python3 - "$S28_ACCEL/build.sh" <<'PY' | bash -s -- "$base.o"
from pathlib import Path
import sys
src=Path(sys.argv[1]).read_text()
for a,b in [
        ('export S28_ACCEL=$(cd "$(dirname "$0")" && pwd -P)',':'),
        ('python3 -B "$S28_ACCEL/tune.py";',
         'python3 -B "$S28_ACCEL/tune.py"; python3 -B "$S30_ACCEL/tune.py"; python3 -B "$S31_ACCEL/tune.py"; python3 -B "$S32_ACCEL/tune.py"; python3 -B "$S33_ACCEL/tune.py"; python3 -B "$S39_KERNEL/jpeg.py";')]:
    if src.count(a)!=1: raise RuntimeError(a)
    src=src.replace(a,b)
print(src)
PY
python3 -B "$S28_ACCEL/../color/generate.py" "$base.color.c"
python3 -B "$S31_ACCEL/color.py" "$base.color.c"
python3 -B "$S32_ACCEL/color.py" "$base.color.c"
python3 -B "$S33_ACCEL/color.py" "$base.color.c"
python3 -B "$S36_ACCEL/color.py" "$base.color.c"
python3 -B "$S39_KERNEL/color.py" "$base.color.c"
arm-none-eabi-gcc -O2 -ffreestanding -fno-strict-aliasing -fwrapv \
    -mcpu=arm946e-s -marm -mfloat-abi=soft -fno-common -fno-stack-protector \
    -fno-unwind-tables -fno-asynchronous-unwind-tables \
    -I "$S30_ACCEL/../../s11/color" -I "$S30_ACCEL/../../s12/color" \
    -c "$base.color.c" -o "$base.color"
arm-none-eabi-ld -r -T "$S30_ACCEL/../../s13/codec.ld" -o "$obj" "$base.o" "$base.color"
arm-none-eabi-size "$obj"
sha256sum "$obj"
