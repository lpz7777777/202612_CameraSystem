#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Isolate only the colour stage. The same S24 JPEG object is linked twice.
set -euo pipefail
cd "$(dirname "$0")/../../.."
exp=firmware/s25/color
tmp=$(mktemp -d)
dst=${1:?specify a fresh output directory}
mkdir -p "$dst"
trap 'python3 -B -c "import shutil,sys;shutil.rmtree(sys.argv[1])" "$tmp"' EXIT
export PYTHONDONTWRITEBYTECODE=1
# link.sh supplies the frozen S21/S24 baseline, C block counter and stubs.
bash firmware/s21/accel/link.sh "$tmp" --calibrated
cmp "$tmp/s21.o" build/700D.115-s24/ML/FILM/JSTREAM.MO
mv "$tmp/s21.elf" "$tmp/ref.elf"
mv "$tmp/jstream.color.c" "$tmp/ref.c"
python3 -B firmware/s21/accel/prepare_color.py "$tmp/jstream.o"
python3 -B "$exp/generate.py" "$tmp/jstream.color.c"
arm-none-eabi-gcc -O2 -ffreestanding -fno-strict-aliasing -fwrapv -mcpu=arm946e-s -marm -mfloat-abi=soft -fno-common -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
    -I firmware/s11/color -I firmware/s12/color -c "$tmp/jstream.color.c" -o "$tmp/color.o"
arm-none-eabi-ld -r -T firmware/s13/codec.ld -o "$tmp/new.o" "$tmp/jstream.o" "$tmp/color.o"
ml=$(cat ~/ml700d-work/s20.path)/platform/700D.115/build
arm-none-eabi-gcc -march=armv5te -marm -mfloat-abi=soft -Os -ffreestanding \
    -fno-builtin -nostdlib -Wl,-Ttext=0x10000,-ejs_open -o "$tmp/new.elf" \
    "$ml"/lib_a-{memcpy-stub,memset,memccpy}.o "$ml"/{memcmp,strncpy}.o "$tmp/trap.c" "$tmp/new.o" -lgcc
arm-none-eabi-size "$tmp/ref.elf" "$tmp/new.elf"
python3 -B - "$tmp" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
code=Path('firmware/s21/accel/profile.py').read_text()
code=code.replace('Path(__file__).resolve().parents[3]','Path.cwd()')
code=code.replace('{3100:2,3101:7,3102:9}[number]','6')
code=code.replace("s20-inspect/card","s24-field/card")
(p/'measure.py').write_text(code)
PY
run() {
    for n; do
        for ver in ref new; do
            python3 -B "$tmp/measure.py" "$tmp" "$n" "$ver" >"$dst/$ver-$n.log" 2>&1 || {
                tail -10 "$dst/$ver-$n.log";return 1;
            }
            cp "$tmp/$ver-$n.json" "$dst/"
            echo "PASS $ver $n"
        done
    done
}
shift
if test "$#" -eq 0; then set -- 3145 3146 3147 3148 3149; fi
pids=()
for n; do run "$n" & pids+=("$!"); done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
exit "$rc"
