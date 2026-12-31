#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
python3 -B research/s39/encode/results.py --generate "$dir/ref" --json "$dir/model.json"
gcc -O2 -fsanitize=undefined,address -fno-sanitize-recover=all -no-pie -Wall -fwrapv \
    -I firmware/s11/color -I firmware/s12/color firmware/s39/host/band.c \
    private/organization/s36-tests/grade/jstream.color.c -o "$dir/check"
"$dir/check" "$dir/ref"
