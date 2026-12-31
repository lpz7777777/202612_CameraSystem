#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reject malformed strips and test the fast path against deliberately hard inputs."""
from pathlib import Path
from random import Random
import subprocess
import tempfile
from experiment import HERE,Host,compile_test,tail,Join,W,H,parse,need,SOI,EOI


def cases(tmp):
    compile_test(tmp)
    host=Host(tmp)
    rng=Random(700115)
    rows=8
    neutral=bytes([128])*(W*rows*2)
    plain=host.encode(neutral,rows)
    core=parse(plain).core
    begin=2+len(core)
    def changed(i):
        return plain[:i]+bytes([plain[i]^1])+plain[i+1:]
    rejected=0
    def failure(ok,label):
        nonlocal rejected
        need(not ok,label)
        rejected+=1
    for invalid in [0,1,7,9,24,3456]:
        failure(Join(tmp,invalid).open,'height accepted')
    controls={
        'no data':b'', 'quantization':changed(7),
        'DC table':changed(plain.index(b'\xff\xc4')+22),
        'sampling':changed(plain.index(b'\xff\xc0')+11),
        'SOS':changed(begin-1),'APP1':SOI+b'\xff\xe1\0\2'+plain[2:],
        'embedded RST':plain[:begin+20]+b'\xff\xd0'+plain[begin+20:],
        'unsupported DRI':host.encode(neutral,8,restart=9),
        'truncated header':plain[:22]+EOI,'truncated scan':plain[:-3]+EOI,
        'extra byte':plain[:-2]+b'\x00'+EOI,'bad EOI':plain[:-1],
        'no bits':plain[:begin]+EOI,'short code':plain[:begin]+b'\xff\x00'*25+EOI,
        'band height':host.encode(neutral*2,16),
        'second scan':plain[:-2]+plain[begin-14:],
        'unaligned':plain[:begin]+b'\xff'+plain[begin:],
    }
    for label,b in controls.items():
        s=Join(tmp,8)
        failure(s.band(0,b),label)
        need(not s.band(0,plain) and not s.finish(),'error was not sticky')
    s=Join(tmp,8)
    failure(s.band(1,plain),'out of order')
    s=Join(tmp,8)
    need(s.band(0,plain),'first strip')
    failure(s.band(0,plain),'duplicate')
    s=Join(tmp,8)
    failure(s.finish(),'empty file')
    s=Join(tmp,8)
    need(s.band(0,plain),'first strip')
    failure(s.finish(),'incomplete file')
    failure(Join(tmp,8,limit=10).open,'header write error')
    first=Join(tmp,8,limit=len(core))
    # Neutral 8-row scan = 810 bytes, so the 1 KiB sink flushes in band 2.
    need(first.band(0,plain),'unexpected flush')
    failure(first.band(1,plain),'scan write error')
    failure(first.band(1,plain),'activity after sink error')
    s=Join(tmp,8)
    for i in range(H//8): need(s.band(i,plain),'neutral')
    failure(s.band(H//8,plain),'too many strips')
    print('PASS',rejected,'dimension, ordering, table, marker, entropy and sink failure checks')
    maximum=0
    for index,shape in enumerate(('constant','horizontal bars','checkerboard','high-frequency noise')):
        s=Join(tmp,8)
        f=Join(tmp,8)
        fast=0
        whole=bytearray()
        for i in range(H//rows):
            if index==0:packed=bytes((128,30,128,30))*(W*4)
            if index==1:packed=bytes((0,255,235,0) if i%2 else (255,0,30,255))*(W*4)
            if index==2:
                a=(0,255,255,0)
                b=(255,0,0,255)
                packed=(bytes(a+b)*(W//4)+bytes(b+a)*(W//4))*4
            if index==3:packed=rng.randbytes(W*rows*2)
            whole.extend(packed)
            encoded=host.encode(packed,rows)
            maximum=max(maximum,len(encoded))
            rc=f.fast(i,encoded,tail(packed))
            fast+=int(rc==2)
            need(rc and s.band(i,encoded),'synthetic strip')
        need(s.finish() and f.finish(),'synthetic finish')
        need(f.out==s.out and SOI+s.out==host.encode(bytes(whole),H),'synthetic bit mismatch')
        print('PASS',shape,'432 bands',fast,'fast',432-fast,'fallback, all bytes exact')
    print('Maximum 8-line JPEG bytes among synthetic strips',maximum)
    # Negative control: an unrelated MCU can change the next boundary. Never
    # enable this path based solely on dimensions, table bytes or EOI.
    a=Join(tmp,8)
    b=Join(tmp,8)
    for i in range(H//8):
        need(a.fast(i,plain,tail(neutral)) and b.fast(i,plain,bytes(256)),'mismatch control')
    need(a.finish() and b.finish() and a.out!=b.out,'bad tail was not detected by comparison')
    print('PASS negative control, unrelated UYVY tail changes joined bytes despite matching headers')
    print(subprocess.check_output(['arm-none-eabi-size','stitch.o'],cwd=tmp,text=True),end='')


if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=HERE,prefix='controls-') as tmp:
        cases(Path(tmp))
