#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# One local 700D JPEG, ten developments. Never create a photo on disk.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
mapfile -d '' -t originals < <(find private/camera/s11-originals/DCIM -type f -name '*.JPG' -print0 | sort -z)
if (( ! ${#originals[@]} )); then
    echo 'No local 700D backup JPEG found.' >&2
    exit 2
fi
base=$(pwd -P)/tools
tmp=$(mktemp -d "$base/.full-test-XXXXXXXX")
cleanup() {
    if [[ -d "$tmp" && $(realpath -- "$tmp") == "$base"/.full-test-???????? ]]; then
        rm -rf -- "$tmp"
    fi
}
trap cleanup EXIT
bash firmware/s11/jpeg/build.sh "$tmp/libjs.so" --host
gcc -std=gnu11 -O3 -fno-strict-aliasing -Wall -Wextra -Werror \
    tools/s11_full_test.c firmware/s11/color/color.c \
    -L"$tmp" -Wl,-rpath,'$ORIGIN' -ljs -o "$tmp/full"
"$tmp/full" "${originals[0]}"
