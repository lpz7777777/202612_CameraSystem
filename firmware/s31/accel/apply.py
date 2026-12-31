#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Allow verified S30.x work tickets. Never alter an actual ticket."""
from pathlib import Path
here=Path(__file__).resolve().parent
pin=(here/'../../s30/accel/lab_codec.h').read_text()
if '#define LAB_CODEC_HASH 3132393827u' not in pin:
    raise ValueError('Unknown previous JPEG engine')
p=Path('src/pending.inc')
s=p.read_text()
old='r->engine!=LAB_CODEC_HASH && '
if s.count(old)!=1 or '3132393827u' in s:
    raise ValueError('Unexpected ticket check')
p.write_text(s.replace(old,old+'r->engine!=3132393827u && '))
