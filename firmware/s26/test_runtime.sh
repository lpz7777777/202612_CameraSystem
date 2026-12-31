#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -f "$tmp/mem.h" "$tmp/check"; rmdir "$tmp"' EXIT
touch "$tmp/mem.h"
gcc -std=c11 -Wall -Wextra -Werror -O2 -fno-omit-frame-pointer -no-pie \
    -fsanitize=address,undefined -fno-sanitize-recover=all \
    -I "$tmp" -I src/runtime -I src/menu test_runtime.c -o "$tmp/check"
"$tmp/check"
