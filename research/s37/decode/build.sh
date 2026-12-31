#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -eu
cd "$(dirname "$0")/../../.."
host=$PWD/research/s37/decode
out=$PWD/private/organization/s37-tests/decode
a=$PWD/firmware/s11/jpeg/jpegsrc.v10.tar.gz
printf '%s  %s\n' 8b9eaa13242690ebd03e1728ab1edf97a81a78ed6e83624d493655f31ac95ab5 "$a" | sha256sum -c -
mkdir -p "$out"
cd "$out"
export TMPDIR="$out"
if [ ! -f jpeg-10/.libs/libjpeg.a ]; then
    tar -xzf "$a" --no-same-owner
    (cd jpeg-10 && bash configure --disable-shared --enable-static && make -j4 libjpeg.la) > ijg-build.log
fi
gcc -std=c11 -Wall -Werror -O2 -I jpeg-10 "$host/ref.c" jpeg-10/.libs/libjpeg.a -lm -o rawref
gcc -std=c11 -Wall -Werror -O2 -I jpeg-10 "$host/../../s34/decode/thumb_ref.c" jpeg-10/.libs/libjpeg.a -lm -o synthetic
