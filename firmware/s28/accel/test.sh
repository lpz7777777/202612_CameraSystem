#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/{count.so,trap.c,modules.sha256,s20.elf,s21.elf,s27.elf,s28.elf};rmdir "$tmp"' EXIT
bash "$here/link.sh" "$tmp" --release
python3 -B "$here/jpeg.py" "$tmp"
python3 -B "$here/films.py" "$tmp"
python3 -B "$here/blocks.py" "$tmp"
python3 -B "$here/traffic.py" "$tmp"
python3 -B "$here/bounds.py" "$tmp"
python3 -B "$here/unpack.py" "$tmp"
# The standalone encoder harness needs a C oracle (s15_pack, S20), while
# jpeg.py above compares the actual S27/S28 ARM packers.
bash "$here/../../s21/accel/link.sh" "$tmp" --old
python3 -B "$here/../../s21/accel/coefficients.py" "$tmp"
