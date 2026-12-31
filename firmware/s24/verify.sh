#!/usr/bin/env bash
# Verify only the pinned S24 build. All camera I/O in --camera targets disposable images.
set -euo pipefail
cd "$(dirname "$0")/../.."
case "${1:-}" in ""|--camera) ;; *) echo "usage: $0 [--camera]" >&2; exit 2 ;; esac
export STUDIO_S15_RELEASE=s24 SOURCE_DATE_EPOCH=1797848100
export PYTHONDONTWRITEBYTECODE=1
(
    cd build/700D.115-s24
    manifest=../../firmware/s24/release.sha256
    test "$(wc -l < "$manifest")" = 86
    test "$(find . -type f | wc -l)" = 86
    sha256sum --strict --quiet -c "$manifest"
)
echo "PASS S24 86 release files"
work=$(mktemp -d)
trap 'rm -f "$work/shelf"; rmdir "$work"' EXIT
gcc -std=c11 -Wall -Werror -O2 -fsanitize=address,undefined -no-pie -I firmware/s24/src/menu firmware/s24/display/test_shelf.c -o "$work/shelf"
"$work/shelf"
python3 -B firmware/s24/test_interwork.py
bash firmware/s24/test_runtime.sh
python3 -B firmware/s24/params/test_params.py
python3 -B firmware/s24/params/test_lv_inputs.py
python3 -B firmware/s24/display/test_display.py
python3 -B firmware/s24/test_storage.py
python3 -B firmware/s24/display/test_arm.py
if [[ ${1:-} == --camera ]]; then
    cmp firmware/s24/release.sha256 "$(cat ~/ml700d-work/s24.path)/payload.sha256"
    python3 -B emulation/run.py --build s24 --test
    python3 -B emulation/film_transition.py --build s24 --av --repeat 2
    python3 -B emulation/s6_av.py --build s24 --saved
    python3 -B emulation/s10_test.py
    python3 -B emulation/s10_write_test.py --trace
    python3 -B emulation/s10_dial_test.py --trace
    python3 -B emulation/s10_slots_test.py
    python3 -B firmware/s24/display/test_camera.py
    python3 -B firmware/s24/display/test_camera.py --flip
    python3 -B emulation/s16_runtime_monitor.py
    python3 -B emulation/s24_personal.py
    python3 -B emulation/s24_center.py
    python3 -B emulation/s24_dash.py
    python3 -B emulation/s24_live.py --case finder compact guides compare
    for mode in regular slow native always nomem corrupt; do
        python3 -B emulation/s16_live_test.py --tree s24 --mode "$mode"
    done
    python3 -B emulation/s5_reboot.py --build s24 --missing-art
    python3 -B emulation/s18_queue.py
    python3 -B emulation/s18_queue.py --borrow-dma
    python3 -B emulation/s21_delete.py
    python3 -B emulation/s23_art.py --build s24 --theme C --spin
    python3 -B emulation/s23_art.py --build s24 --theme E --list-first --spin
    python3 -B emulation/s24_art_jobs.py
    python3 -B emulation/s24_art_jobs.py --empty
    for first in 3133 3135; do
        python3 -B private/organization/s22_field.py --build s24 --first "$first"
    done
    python3 -B private/organization/s24_real.py --reboot
    python3 -B private/organization/s24_real.py --case stopjpg stopraw burst powerjpg powerraw tamperraw
    python3 -B private/organization/s24_real.py --case legacyjpg legacyraw checkedjpg checkedraw noentry
    python3 -B private/organization/s24_real.py --case badseal samplejpg sampleraw replace lostraw
fi
echo "PASS S24 ${1:-host} checks"
