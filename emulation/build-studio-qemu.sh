#!/usr/bin/env bash
# Rebuild only the local 700D WB-shift test emulator. No camera files needed.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base="$HOME/ml700d-qemu"
rev=4b667a1d3c08ab7a55835d15ddbd884fa754946d
cd "$base"
src=qemu-studio
out=build-studio
patchfile="$here/700D-wb-shift.patch"
test -f "$patchfile"
test "$(git -C qemu rev-parse HEAD)" = "$rev"
test ! -L "$src"
test ! -L "$out"
original=$(sha256sum build/arm-softmmu/qemu-system-arm)
if [[ ! -e "$src" ]]; then
    git -C qemu diff --quiet HEAD -- hw/eos/mpu_spells/700D.h
    cp -a qemu "$src"
    patch -d "$src" --batch --fuzz=0 -p1 < "$patchfile"
fi
test "$(git -C "$src" rev-parse HEAD)" = "$rev"
patch -d "$src" --force --reverse --dry-run --fuzz=0 -p1 < "$patchfile"
. ./env.sh
mkdir -p "$out"
(
    cd "$out"
    if [[ ! -e config-host.mak ]]; then
        ../qemu-studio/configure --target-list=arm-softmmu --enable-plugins \
            --disable-docs --disable-vnc --disable-gtk --enable-sdl --disable-vte \
            --disable-werror --disable-git-update --enable-capstone=system \
            --disable-slirp --disable-xen --disable-opengl --disable-virglrenderer \
            --disable-linux-user --disable-kvm --disable-libusb --disable-curses \
            --disable-guest-agent --disable-bzip2 --disable-seccomp --disable-nettle \
            --disable-gnutls --extra-cflags="-Wno-deprecated-declarations -fno-common" \
            --extra-ldflags="-Wl,-rpath-link,$LIBBASE -Wl,-rpath-link,$LIBBASE/pulseaudio -L$LIBBASE"
    fi
    grep -Fxq "SRC_PATH=$base/$src" config-host.mak
    # Link the Ubuntu X11 runtime instead of a static archive from local/.
    make -j12 GIT_SUBMODULES='' SDL_LIBS='-lSDL2 -l:libX11.so.6' X11_LIBS='-l:libX11.so.6'
    arm-softmmu/qemu-system-arm --version
)
echo "$original" | sha256sum -c -
echo "Studio QEMU  $base/$out/arm-softmmu/qemu-system-arm"
