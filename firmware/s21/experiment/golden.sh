#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Private, offline host reference. Read only from archived fixtures.
set -euo pipefail
cd "$(dirname "$0")/../../.."
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/{replay,js.so,js.color.c,*-replayed.jpg,*-input.rgb,*-camera.rgb}; rmdir "$tmp"' EXIT
q=private/organization/s20-inspect
dir=private/organization/s21-tests/golden
bash firmware/s21/accel/build.sh "$tmp/js.so" --host
python3 -B firmware/s21/experiment/calibrate.py "$tmp/js.color.c"
gcc -std=gnu99 -O2 -fwrapv -fno-strict-aliasing -I firmware/s15/jpeg -I firmware/s11/color -I firmware/s12/color \
    "$q/replay/replay.c" "$tmp/js.color.c" "$tmp/js.so" -o "$tmp/replay"
mkdir -p "$dir"
for n in "$@"; do
    case "$n" in
        3089) id=01; src=private/backups/before-s15a-20261221-034821/ML/FILM/BACKUP/100CANON ;;
        3086) id=06; src=private/camera/s12-errors/DCIM/100CANON ;;
        3100|3101|3102)
            case "$n" in 3100) id=02 ;; 3101) id=07 ;; 3102) id=09 ;; esac
            src="$q/card/ML/FILM/BACKUP/100CANON" ;;
        *) exit 2 ;;
    esac
    "$tmp/replay" "$src/IMG_$n.JPG" "firmware/s11/color/pack/$id.BIN" "$id" "$tmp/$n"
    file="$dir/$n.jpg"
    if [[ -e "$file" ]]; then cmp "$tmp/$n-replayed.jpg" "$file"
    else cp -n "$tmp/$n-replayed.jpg" "$file"; fi
    sha256sum "$file"
    stat -c %s "$file"
done
