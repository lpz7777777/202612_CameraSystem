#!/usr/bin/env python3
"""Require the exact reviewed object before assembly of the S39 camera program."""
from pathlib import Path
import hashlib
import sys

data=Path(sys.argv[1]).read_bytes()
digest=hashlib.sha256(data).hexdigest()
value=2166136261
for byte in data:
    value=((value^byte)*16777619)&0xffffffff
header=(f'/* JSTREAM.MO SHA-256 {digest} */\n'
        f'#define LAB_CODEC_BYTES {len(data)}u\n#define LAB_CODEC_HASH {value}u\n').encode()
pin=Path(__file__).with_name('lab_codec.h')
if sys.argv[2:]==['--pin']:
    pin.write_bytes(header)
elif sys.argv[2:] or not pin.is_file() or pin.read_bytes()!=header:
    raise SystemExit("S39 unreviewed codec "+digest)
print('S39',digest)
