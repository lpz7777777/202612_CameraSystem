#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Allow verified S33 work tickets. Never alter an actual ticket."""
from pathlib import Path
here=Path(__file__).resolve().parent
pin=(here/'../../s33/accel/lab_codec.h').read_text()
if '#define LAB_CODEC_HASH 2072137444u' not in pin:
    raise ValueError('Unknown previous JPEG engine')
p=Path('src/pending.inc')
s=p.read_text()
old='r->engine!=LAB_CODEC_HASH && '
if s.count(old)!=1 or '2072137444u' in s:
    raise ValueError('Unexpected ticket check')
p.write_text(s.replace(old,old+'r->engine!=2072137444u && '))
