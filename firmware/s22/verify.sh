#!/usr/bin/env bash
# Verify only the pinned S22 build. All camera I/O in --camera targets disposable images.
set -euo pipefail
cd "$(dirname "$0")/../.."
case "${1:-}" in ""|--camera) ;; *) echo "usage: $0 [--camera]" >&2; exit 2 ;; esac
export STUDIO_S15_RELEASE=s22 SOURCE_DATE_EPOCH=1797842806
export PYTHONDONTWRITEBYTECODE=1
(
    cd build/700D.115-s22
    manifest=../../firmware/s22/release.sha256
    test "$(wc -l < "$manifest")" = 82
    test "$(find . -type f | wc -l)" = 82
    sha256sum --strict --quiet -c "$manifest"
)
echo "PASS S22 82 release files"
bash firmware/s22/test_runtime.sh
python3 -B firmware/s22/params/test_params.py
python3 -B firmware/s22/display/test_display.py
python3 -B firmware/s22/test_storage.py
python3 -B firmware/s22/display/test_arm.py
if [[ ${1:-} == --camera ]]; then
    cmp firmware/s22/release.sha256 "$(cat ~/ml700d-work/s22.path)/payload.sha256"
    python3 -B emulation/run.py --build s22 --test
    python3 -B emulation/film_transition.py --build s22 --av --repeat 2
    python3 -B emulation/s6_av.py --build s22 --saved
    python3 -B emulation/s10_test.py
    python3 -B emulation/s10_write_test.py --trace
    python3 -B emulation/s10_dial_test.py --trace
    python3 -B emulation/s10_slots_test.py
    python3 -B firmware/s22/display/test_camera.py
    python3 -B firmware/s22/display/test_camera.py --flip
    python3 -B emulation/s18_queue.py
    python3 -B emulation/s21_delete.py
    for first in 3133 3135; do
        python3 -B private/organization/s22_field.py --build s22 --first "$first"
    done
    python3 -B private/organization/s22_real.py --reboot
    python3 -B private/organization/s22_real.py --case stopjpg stopraw burst powerjpg powerraw tamperraw
fi
echo "PASS S22 ${1:-host} checks"
