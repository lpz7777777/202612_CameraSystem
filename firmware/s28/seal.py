#!/usr/bin/env python3
"""Pin the precise JPEG+color object reviewed against S24 captures."""
import hashlib
from pathlib import Path
import sys

src = Path(sys.argv[1])
data = src.read_bytes()
v = 2166136261
for x in data:
    v = ((v ^ x) * 16777619) & 0xffffffff
header = (f'/* JSTREAM.MO SHA-256 {hashlib.sha256(data).hexdigest()} */\n'
          f'#define LAB_CODEC_BYTES {len(data)}u\n#define LAB_CODEC_HASH {v}u\n').encode()
pin = Path(__file__).resolve().parent/"src/lab/lab_codec.h"
if sys.argv[2:] == ["--pin"]:
    pin.write_bytes(header)
elif sys.argv[2:] or pin.read_bytes() != header:
    print(header.decode())
    raise SystemExit("Unreviewed JSTREAM.MO. Recheck the codec, then run seal.py <object> --pin explicitly.")
print("S28",header.decode().strip())
