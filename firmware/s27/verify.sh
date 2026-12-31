#!/usr/bin/env bash
# Verify only the pinned S27 build. All camera I/O in --camera targets disposable images.
set -euo pipefail
cd "$(dirname "$0")/../.."
case "${1:-}" in ""|--camera) ;; *) echo "usage: $0 [--camera]" >&2; exit 2 ;; esac
export STUDIO_S15_RELEASE=s27 SOURCE_DATE_EPOCH=1797848100
export PYTHONDONTWRITEBYTECODE=1
(
    cd build/700D.115-s27
    manifest=../../firmware/s27/release.sha256
    test "$(wc -l < "$manifest")" = 86
    test "$(find . -type f | wc -l)" = 86
    sha256sum --strict --quiet -c "$manifest"
)
echo "PASS S27 86 release files"
work=$(mktemp -d)
trap 'rm -f "$work/shelf" "$work/arena"; rmdir "$work"' EXIT
gcc -std=c11 -Wall -Werror -O2 -fsanitize=address,undefined -no-pie -I firmware/s27/src/menu firmware/s27/display/test_shelf.c -o "$work/shelf"
"$work/shelf"
gcc -std=c11 -Wall -Werror -O2 -fsanitize=address,undefined -no-pie firmware/s27/memory/test.c -o "$work/arena"
"$work/arena"
python3 -B firmware/s27/test_interwork.py
python3 -B firmware/s27/ram/test_arm.py
bash firmware/s27/test_runtime.sh
python3 -B firmware/s27/io/test_compare.py
python3 -B firmware/s27/test_sum.py
bash firmware/s27/accel/test.sh
python3 -B firmware/s27/color/verify.py
python3 -B firmware/s27/test_burst.py
python3 -B firmware/s27/params/test_params.py
python3 -B firmware/s27/params/test_lv_inputs.py
python3 -B firmware/s27/display/test_display.py
python3 -B firmware/s27/test_storage.py
python3 -B firmware/s27/display/test_arm.py
if [[ ${1:-} == --camera ]]; then
    cmp firmware/s27/release.sha256 "$(cat ~/ml700d-work/s27.path)/payload.sha256"
    python3 -B firmware/s27/ram/test_boot.py
    python3 -B firmware/s27/ram/test_boot.py --deny
    python3 -B firmware/s27/io/test_io.py
    python3 -B emulation/run.py --build s27 --test
    python3 -B emulation/film_transition.py --build s27 --av --repeat 2
    python3 -B emulation/s6_av.py --build s27 --saved
    python3 -B emulation/s10_test.py
    python3 -B emulation/s10_write_test.py --trace
    python3 -B emulation/s10_dial_test.py --trace
    python3 -B emulation/s10_slots_test.py
    python3 -B firmware/s27/display/test_camera.py
    python3 -B firmware/s27/display/test_camera.py --flip
    python3 -B emulation/s16_runtime_monitor.py
    python3 -B emulation/s27_personal.py
    python3 -B emulation/s27_preferences.py
    python3 -B emulation/s27_center.py
    python3 -B emulation/s27_dash.py
    python3 -B emulation/s27_live.py --case finder compact guides compare
    for mode in regular slow native always nomem corrupt; do
        python3 -B emulation/s16_live_test.py --tree s27 --mode "$mode"
    done
    python3 -B emulation/s5_reboot.py --build s27 --missing-art
    python3 -B emulation/s18_queue.py
    python3 -B emulation/s18_queue.py --borrow-dma
    python3 -B emulation/s21_delete.py
    python3 -B emulation/s23_art.py --build s27 --theme C --spin
    python3 -B emulation/s23_art.py --build s27 --theme E --list-first --spin
    python3 -B emulation/s27_art_jobs.py
    python3 -B emulation/s27_art_jobs.py --empty
    for first in 3133 3135; do
        python3 -B private/organization/s22_field.py --build s27 --first "$first"
    done
    for version in s27; do
        for n in 1 2 3; do
            for first in 3145 3147; do
                python3 -Bu private/organization/s27_field.py --build "$version" --first "$first" --timeout 680
            done
        done
    done
    python3 -Bu private/organization/s27_field.py --first 3148 --burst --timeout 680
    for first in 3150 3152 3154 3156; do
        case "$first" in
            3150) mode=(--memory wide) ;;
            3152) mode=(--memory borrow) ;;
            3154) mode=(--burst --memory split) ;;
            3156) mode=(--burst --no-align) ;;
        esac
        python3 -Bu private/organization/s27_field.py --first "$first" "${mode[@]}" --timeout 680
    done
    python3 -B private/organization/s27_real.py --reboot
    python3 -B private/organization/s27_real.py --case stopjpg stopraw burst powerjpg powerraw tamperraw
    python3 -B private/organization/s27_real.py --case legacyjpg legacyraw checkedjpg checkedraw noentry
    python3 -B private/organization/s27_real.py --case badseal samplejpg sampleraw replace lostraw
fi
echo "PASS S27 ${1:-host} checks"
