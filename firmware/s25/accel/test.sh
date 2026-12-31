#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/{count.so,trap.c,modules.sha256,s20.elf,s21.elf,s24.elf,s25.elf};rmdir "$tmp"' EXIT
bash "$here/link.sh" "$tmp" --release
for suite in jpeg tables; do
    python3 -B "$here/../../s21/accel/check.py" "$tmp" "$suite"
done
python3 -B "$here/films.py" "$tmp"
python3 -B "$here/blocks.py" "$tmp"
# The standalone encoder harness needs a C oracle (s15_pack, S20), while
# check.py above compares the actual S24/S25 ARM packers.
bash "$here/../../s21/accel/link.sh" "$tmp" --old
python3 -B "$here/../../s21/accel/coefficients.py" "$tmp"
