#!/usr/bin/env bash
# Run with bash under WSL Ubuntu. No card access or automatic deployment.
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
if [[ "${1:-}" == s39 ]]; then shift; exec bash "$project/tools/build_link.sh" --s39 "$@"; fi
if [[ "${1:-}" == s38a ]]; then shift; exec bash "$project/tools/build_link.sh" --s38a "$@"; fi
if [[ "${1:-}" == s38 ]]; then shift; exec bash "$project/tools/build_link.sh" --s38 "$@"; fi
if [[ "${1:-}" == s37a ]]; then shift; exec bash "$project/tools/build_link.sh" --s37a "$@"; fi
if [[ "${1:-}" == s37 ]]; then shift; exec bash "$project/tools/build_link.sh" --s37 "$@"; fi
if [[ "${1:-}" == s36a ]]; then shift; exec bash "$project/tools/build_link.sh" --s36a "$@"; fi
if [[ "${1:-}" == s36 ]]; then shift; exec bash "$project/tools/build_link.sh" --s36 "$@"; fi
if [[ "${1:-}" == s35a ]]; then shift; exec bash "$project/tools/build_link.sh" --s35a "$@"; fi
if [[ "${1:-}" == s35 ]]; then shift; exec bash "$project/tools/build_link.sh" --s35 "$@"; fi
if [[ "${1:-}" == s34 ]]; then shift; exec bash "$project/tools/build_link.sh" --s34 "$@"; fi
if [[ "${1:-}" == s33 ]]; then shift; exec bash "$project/tools/build_link.sh" --s33 "$@"; fi
if [[ "${1:-}" == s32 ]]; then shift; exec bash "$project/tools/build_link.sh" --s32 "$@"; fi
if [[ "${1:-}" == s31 ]]; then shift; exec bash "$project/tools/build_link.sh" --s31 "$@"; fi
if [[ "${1:-}" == s30b ]]; then shift; exec bash "$project/tools/build_link.sh" --s30b "$@"; fi
if [[ "${1:-}" == s30a ]]; then shift; exec bash "$project/tools/build_link.sh" --s30a "$@"; fi
if [[ "${1:-}" == s30 ]]; then shift; exec bash "$project/tools/build_link.sh" --s30 "$@"; fi
if [[ "${1:-}" == s29b ]]; then shift; exec bash "$project/tools/build_link.sh" "$@"; fi
if [[ "${1:-}" == s29a ]]; then shift; exec bash "$project/tools/build_s29a.sh" "$@"; fi
if [[ "${1:-}" == s29 ]]; then exec bash "$project/tools/build_s29.sh"; fi
if [[ "${1:-}" == s28 ]]; then exec bash "$project/tools/build_s28.sh"; fi
if [[ "${1:-}" == s27 ]]; then exec bash "$project/tools/build_s27.sh"; fi
if [[ "${1:-}" == s26 ]]; then exec bash "$project/tools/build_s26.sh"; fi
if [[ "${1:-}" == s25 ]]; then exec bash "$project/tools/build_s25.sh"; fi
if [[ "${1:-}" == s24 ]]; then exec bash "$project/tools/build_s24.sh"; fi
if [[ "${1:-}" == s23 ]]; then exec bash "$project/tools/build_s23.sh"; fi
if [[ "${1:-}" == s22 ]]; then exec bash "$project/tools/build_s22.sh"; fi
work="$HOME/ml700d-work"
mkdir -p "$work"
if [[ -x "$work/env/usr/bin/arm-none-eabi-gcc" ]]; then
    export PATH="$work/env/usr/bin:$PATH"
    export PYTHONPATH="$work/env/usr/lib/python3/dist-packages:${PYTHONPATH:-}"
    export LD_LIBRARY_PATH="$work/env/usr/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"
fi
case "${1:-camera}" in
    camera) mode=camera; qemu=n; tag=ZH1; out="$project/build/700D.115-zh" ;;
    studio) mode=studio; qemu=n; tag=S2; out="$project/build/700D.115-studio" ;;
    s3) mode=s3; qemu=n; tag=S3; out="$project/build/700D.115-s3" ;;
    s4) mode=s4; qemu=n; tag=S4; out="$project/build/700D.115-s4" ;;
    s5) mode=s5; qemu=n; tag=S5; out="$project/build/700D.115-s5" ;;
    s6) mode=s6; qemu=n; tag=S6; out="$project/build/700D.115-s6" ;;
    s7) mode=s7; qemu=n; tag=S7; out="$project/build/700D.115-s7" ;;
    s21) mode=s15; qemu=n; tag=S21; out="$project/build/700D.115-s21" ;;
    s20) mode=s15; qemu=n; tag=S20; out="$project/build/700D.115-s20" ;;
    s19) mode=s15; qemu=n; tag=S19; out="$project/build/700D.115-s19" ;;
    s18) mode=s15; qemu=n; tag=S18; out="$project/build/700D.115-s18" ;;
    s17) mode=s15; qemu=n; tag=S17; out="$project/build/700D.115-s17" ;;
    s16) mode=s15; qemu=n; tag=S16; out="$project/build/700D.115-s16" ;;
    s15a) mode=s15; qemu=n; tag=S15a; out="$project/build/700D.115-s15a" ;;
    s15) mode=s15; qemu=n; tag=S15; out="$project/build/700D.115-s15" ;;
    s14) mode=s14; qemu=n; tag=S14; out="$project/build/700D.115-s14" ;;
    s13) mode=s13; qemu=n; tag=S13; out="$project/build/700D.115-s13" ;;
    s12) mode=s12; qemu=n; tag=S12; out="$project/build/700D.115-s12" ;;
    s11) mode=s11; qemu=n; tag=S11; out="$project/build/700D.115-s11" ;;
    s10) mode=s10; qemu=n; tag=S10; out="$project/build/700D.115-s10" ;;
    s9) mode=s9; qemu=n; tag=S9; out="$project/build/700D.115-s9" ;;
    s8) mode=s8; qemu=n; tag=S8; out="$project/build/700D.115-s8" ;;
    qemu) mode=qemu; qemu=y; tag=EMU; out="$project/private/qemu-only" ;;
    *) echo 'Usage: bash tools/build.sh [camera|studio|s3|s4|s5|s6|s7|s8|s9|s10|s11|s12|s13|s14|s15|s15a|s16|s17|s18|s19|s20|s21|s22|s23|s24|s25|s26|s27|s28|s29|s29a|s29b|s30|s30a|s30b|s31|s32|s33|s34|s35|s35a|s36|s36a|s37|s37a|s38|s38a|s39|qemu]' >&2; exit 2 ;;
esac
toolchain=$(dirname "$(command -v arm-none-eabi-gcc)")
archive="$project/vendor/magiclantern-ed3e7c0df.tar.gz"
echo "d1260b057240966c543e25409c1a704d670fe746934928702ffee21bcd2f6eb4  $archive" | sha256sum -c -
target=$mode
if [[ "$tag" == S21 ]]; then target=s21; fi
if [[ "$tag" == S20 ]]; then target=s20; fi
if [[ "$tag" == S19 ]]; then target=s19; fi
if [[ "$tag" == S18 ]]; then target=s18; fi
if [[ "$tag" == S17 ]]; then target=s17; fi
if [[ "$tag" == S16 ]]; then target=s16; fi
if [[ "$tag" == S15a ]]; then target=s15a; fi
src=$(mktemp -d "$work/$target.XXXXXXXX")
tar xzf "$archive" --strip-components=1 -C "$src"
cd "$src"
patch -p1 --fuzz=0 < "$project/firmware/patches/700D-language.patch"
cp -r "$project/firmware/overlay/." .
layer="$mode"
if [[ "$mode" == s10 || "$mode" == s11 || "$mode" == s12 || "$mode" == s13 || "$mode" == s14 || "$mode" == s15 ]]; then layer=s9; fi
if [[ "$layer" == studio || "$layer" == s[3456789] ]]; then
    base=studio
    if [[ "$layer" == s[3456789] ]]; then base=s3; fi
    patch -p1 --fuzz=0 < "$project/firmware/$base/dashboard.patch"
    cp -r "$project/firmware/studio/src/." src/
    python3 "$project/tools/apply_studio.py"
    if [[ "$base" == s3 ]]; then
        python3 "$project/tools/s3_stocks.py" --check
        cp -r "$project/firmware/s3/src/." src/
        python3 "$project/tools/apply_s3.py"
        if [[ "$layer" == s[456789] ]]; then
            cp -r "$project/firmware/s4/src/." src/
            python3 "$project/tools/apply_s4.py"
            if [[ "$layer" == s[56789] ]]; then
                patch -p1 --fuzz=0 < "$project/firmware/s5/menu.patch"
            fi
            if [[ "$layer" == s[6789] ]]; then
                cp -r "$project/firmware/s6/src/." src/
                for change in dashboard lv menu; do
                    patch -p1 --fuzz=0 < "$project/firmware/s6/$change.patch"
                done
                if [[ "$layer" == s[789] ]]; then
                    patch -p1 --fuzz=0 < "$project/firmware/s7/film-transition.patch"
                fi
            fi
        fi
    fi
fi
if [[ "$layer" == s[89] ]]; then
    patch -p1 --fuzz=0 < "$project/firmware/s8/theme-menu.patch"
    cp -r "$project/firmware/s8/src/." src/
    python3 "$project/tools/apply_s8.py"
fi
if [[ "$layer" == s9 ]]; then
    python3 -B "$project/tools/apply_s9.py"
fi
if [[ "$mode" == s10 || "$mode" == s11 || "$mode" == s12 || "$mode" == s13 || "$mode" == s14 || "$mode" == s15 ]]; then
    python3 -B "$project/tools/apply_s10.py"
fi
if [[ "$mode" == s11 || "$mode" == s12 || "$mode" == s13 || "$mode" == s14 || "$mode" == s15 ]]; then
    mkdir -p platform/700D.115/build
    codec="$mode"
    if [[ "$mode" == s13 ]]; then codec=s12; fi
    jpeg_build="$project/firmware/$codec/jpeg/build.sh"
    if [[ "$target" == s19 || "$target" == s20 || "$target" == s21 ]]; then jpeg_build="$project/firmware/s18/accel/build.sh"; fi
    if [[ "$target" == s16 || "$target" == s17 || "$target" == s18 ]]; then jpeg_build="$project/firmware/$target/accel/build.sh"; fi
    if [[ "$target" == s21 ]]; then jpeg_build="$project/firmware/s21/accel/build.sh"; fi
    bash "$jpeg_build" "$src/platform/700D.115/build/jstream.o"
    if [[ "$mode" == s13 || "$mode" == s14 || "$mode" == s15 ]]; then
        obj="$src/platform/700D.115/build/jstream"
        extra=()
        if [[ "$mode" == s14 || "$mode" == s15 ]]; then
            color_src="$project/firmware/$mode/color/color.c"
            if [[ "$target" == s21 ]]; then
                color_src="$obj.color.c"
                python3 -B "$project/firmware/s21/experiment/calibrate.py" "$color_src"
            fi
            # With the QR filter gone the color engine is used only after
            # JPEG binding. Keep the boot heap available for Canon.
            arm-none-eabi-gcc -O2 -ffreestanding -fno-strict-aliasing -fwrapv \
                -mcpu=arm946e-s -marm -mfloat-abi=soft -fno-common -fno-stack-protector \
                -fno-unwind-tables -fno-asynchronous-unwind-tables \
                -I "$project/firmware/s11/color" -I "$project/firmware/s12/color" \
                -c "$color_src" -o "$obj.color"
            extra+=("$obj.color")
            if [[ "$mode" == s15 && "$target" != s18 && "$target" != s19 && "$target" != s20 && "$target" != s21 ]]; then
                palette="$project/firmware/s15/palette.c"
                if [[ "$target" == s17 ]]; then
                    sed -e 's/void pv_bitmap(/void pv_bitmap720(/' -e 's/i<648/i<720/' -e 's/?647-i/?719-i/' "$palette" > "$obj.palette.c"
                    palette="$obj.palette.c"
                fi
                arm-none-eabi-gcc -O2 -ffreestanding -fwrapv -mcpu=arm946e-s -marm -mfloat-abi=soft \
                  -fno-common -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
                  -c "$palette" -o "$obj.palette"
                extra+=("$obj.palette")
            fi
        fi
        arm-none-eabi-ld -r -T "$project/firmware/s13/codec.ld" -o "$obj.merged" "$obj.o" "${extra[@]}"
        test "$(arm-none-eabi-readelf -SW "$obj.merged" | grep -c ' REL ')" = 1
        cp "$obj.merged" "$obj.o"
    fi
    python3 -B "$project/tools/apply_s11.py"
    if [[ "$mode" == s12 || "$mode" == s13 || "$mode" == s14 || "$mode" == s15 ]]; then python3 -B "$project/tools/apply_s12.py"; fi
    if [[ "$mode" == s13 || "$mode" == s14 || "$mode" == s15 ]]; then python3 -B "$project/tools/apply_s13.py"; fi
    if [[ "$mode" == s14 || "$mode" == s15 ]]; then python3 -B "$project/tools/apply_s14.py"; fi
    if [[ "$mode" == s15 ]]; then
        python3 -B "$project/tools/s15_core.py"
        python3 -B "$project/tools/s15_surface.py"
        python3 -B "$project/tools/apply_s15.py"
        if [[ "$target" == s15a || "$target" == s16 || "$target" == s17 || "$target" == s18 || "$target" == s19 || "$target" == s20 || "$target" == s21 ]]; then
            patch -p1 --fuzz=0 < "$project/firmware/s15a/play.patch"
            cp "$project/firmware/s15a/viewer.inc" src/viewer.inc
        fi
    fi
fi
if [[ "$target" == s16 || "$target" == s17 || "$target" == s18 || "$target" == s19 || "$target" == s20 || "$target" == s21 ]]; then
    python3 -B "$project/tools/s16_runtime.py"
    python3 -B "$project/tools/s16_live.py"
    if [[ "$target" == s18 || "$target" == s19 || "$target" == s20 || "$target" == s21 ]]; then
        python3 -B "$project/tools/s18_native.py"
        if [[ "$target" == s19 || "$target" == s20 || "$target" == s21 ]]; then python3 -B "$project/tools/s19_live.py"; fi
        if [[ "$target" == s20 || "$target" == s21 ]]; then python3 -B "$project/tools/s20_raw.py"; fi
        if [[ "$target" == s21 ]]; then
            python3 -B "$project/firmware/s21/shutdown/apply.py"
            python3 -B "$project/tools/s21_work.py"
        fi
    else
        python3 -B "$project/tools/s16_gallery.py"
        if [[ "$target" == s17 ]]; then python3 -B "$project/tools/s17_gallery.py"; fi
    fi
fi
cd platform/700D.115
echo "Source and log: $src"
if ! make -j6 CONFIG_QEMU="$qemu" VERSION="700D.115-$tag" ARM_BINPATH="$toolchain" >"$src/make.log" 2>&1; then
    grep -E 'error:|Error |undefined reference' "$src/make.log" | head -20 || true
    tail -12 "$src/make.log"
    exit 1
fi
language="$mode"
if [[ "$target" == s16 || "$target" == s17 || "$target" == s18 || "$target" == s19 || "$target" == s20 || "$target" == s21 ]]; then language=$target; fi
if [[ "$mode" == s9 ]]; then language=s8; fi
if [[ "$layer" == s7 ]]; then language=s6; fi
if [[ "$target" == s21 ]]; then language=s20; fi
python3 "$project/tools/pack_language.py" build/zip/ML/data/zh_cn.bin --mode "$language"
if [[ "$layer" == s3 ]]; then
    cp "$project/firmware/s3/rolls.dat" build/zip/ML/data/rolls.dat
elif [[ "$layer" == s[456789] ]]; then
    cp "$project/firmware/s4/shelf.dat" build/zip/ML/data/shelf.dat
fi
if [[ "$layer" == s[89] ]]; then
    dials=s8
    if [[ "$layer" == s9 ]]; then dials=s9/iris; fi
    cp "$project/firmware/$dials/dials.dat" build/zip/ML/data/
    cp "$project/firmware/s8/DejaVu.txt" build/zip/ML/fonts/DejaVu.txt
fi
cp "$project/firmware/assets/FusionPixel-OFL.txt" build/zip/ML/fonts/OFL.txt
cp "$project/firmware/assets/COPYING" build/zip/ML/COPYING
test -s build/zip/ML/modules/700D_115.sym
test -s build/zip/ML/modules/lua.mo
if [[ "$mode" == s11 || "$mode" == s12 || "$mode" == s13 || "$mode" == s14 || "$mode" == s15 ]]; then
    mkdir -p build/zip/ML/FILM/{OUT,BACKUP}
    cp build/jstream.o build/zip/ML/FILM/JSTREAM.MO
    cp -r "$project/firmware/s11/color/pack/." build/zip/ML/FILM/
    cp "$project/firmware/s11/jpeg/IJG.txt" build/zip/ML/FILM/ORIGINAL/IJG.TXT
    if [[ "$target" == s16 || "$target" == s17 || "$target" == s18 || "$target" == s19 || "$target" == s20 || "$target" == s21 ]]; then
        cp "$project/firmware/s10/experiments/looks.bin" build/zip/ML/FILM/LIVE.BIN
    fi
    cp "$project/firmware/$target/READ.ME" build/zip/ML/FILM/READ.ME
fi
test -s build/zip/autoexec.bin
mkdir -p "$out"
# No installer, Canon update, user settings or camera dumps in this payload.
cp -r build/zip/ML "$out/"
cp build/zip/autoexec.bin "$out/"
echo "$src" > "$work/$target.path"
sha256sum "$out/autoexec.bin"
