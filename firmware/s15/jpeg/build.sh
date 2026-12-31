#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
base=$(cd "$(dirname "$0")" && pwd -P)
out=$(realpath -m -- "${1:?usage: bash build.sh path/to/jstream.o [--host]}")
scratch=$(mktemp -d "${TMPDIR:-/tmp}/.studiojpeg15-XXXXXXXX")
cleanup() {
    if [[ -d "$scratch" && $(realpath -- "$scratch") == "${TMPDIR:-/tmp}"/.studiojpeg15-???????? ]]; then
        rm -rf -- "$scratch"
    fi
}
trap cleanup EXIT
cd "$base/../../s11/jpeg"
sha256sum -c --quiet <<'DIGEST'
8b9eaa13242690ebd03e1728ab1edf97a81a78ed6e83624d493655f31ac95ab5  jpegsrc.v10.tar.gz
DIGEST
tar -xzf jpegsrc.v10.tar.gz --no-same-owner -C "$scratch"
cp jstream.c jstream.h jthumbnail.inc jconfig.h "$scratch/jpeg-10/"
cd "$scratch/jpeg-10"
# Keep only 8-bit, sequential DCT, Huffman-coded RGB <-> YCbCr. No need
# for backing store, progressive scans, scaled IDCTs, arithmetic or float.
sed -i -E '/^#define[[:blank:]]+(DCT_ISLOW|IDCT_SCALING|SAVE_MARKERS|UPSAMPLE_MERGING)_SUPPORTED/b; /^#define[[:blank:]]+[A-Z0-9_]+_SUPPORTED/d' jmorecfg.h
# Keep only 1x1, 2x1 and 2x2 scaled IDCTs used in 1/8 previews.
# Dropping unused switch cases lets --gc-sections remove the large kernels.
sed -i -E '/^    case \(\((1 << 8\) \+ 1|2 << 8\) \+ [12])\):/b; /^    case \(\([0-9]+ << 8\) \+ [0-9]+\):/,/^      break;/d' jddctmgr.c
files=(
    jcapimin.c jcapistd.c jccoefct.c jccolor.c jcdctmgr.c jchuff.c jcinit.c
    jcmainct.c jcmarker.c jcmaster.c jcomapi.c jcparam.c jcprepct.c jcsample.c
    jdapimin.c jdapistd.c jdcoefct.c jdcolor.c jddctmgr.c jdhuff.c jdinput.c
    jdmainct.c jdmarker.c jdmaster.c jdmerge.c jdpostct.c jdsample.c
    jfdctint.c jidctint.c jutils.c jstream.c
)
flags=(-std=gnu99 -fno-strict-aliasing -fwrapv -ffunction-sections -fdata-sections -fno-common)
cp "$base/jstream.h" jstream.h
python3 "$base/../../s12/jpeg/tune.py"
if [[ ${3:-} != --s13-reference ]]; then python3 "$base/tune.py"; fi
if [[ ${2:-} == --host ]]; then
    gcc "${flags[@]}" -O2 -fPIC -DJS_MEASURE -shared -Wl,-Bsymbolic,-z,defs -o "$out" "${files[@]}"
    exit 0
fi
cp "$base/convert.S" "$base/fdct.S" .
if [[ ${3:-} != --s13-reference ]]; then files+=(convert.S fdct.S); sed -i "s/^jpeg_fdct_islow (/s15_reference_fdct (/" jfdctint.c; fi
arm-none-eabi-gcc "${flags[@]}" -Os -march=armv5te -marm -mfloat-abi=soft \
    -fno-builtin -fno-stack-protector -fno-unwind-tables \
    -fno-asynchronous-unwind-tables -nostdlib -c "${files[@]}"
public=(js_open js_preview_open js_thumbnail_read js_thumbnail js_read js_write js_finish)
if [[ ${3:-} != --s13-reference ]]; then public+=(js_screen); fi
objects=("${files[@]/%.c/.o}")
arm-none-eabi-ld -r --gc-sections "${public[@]/#/-u}" -o merged.o "${objects[@]/%.S/.o}"
arm-none-eabi-objcopy "${public[@]/#/--keep-global-symbol=}" merged.o "$out"
arm-none-eabi-size "$out"
arm-none-eabi-nm -u "$out"
