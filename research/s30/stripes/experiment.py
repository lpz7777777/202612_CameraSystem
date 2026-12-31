#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""700D offline Q95 independent strip tests. All image data stays in memory."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import ctypes as C
import json
import os
import subprocess
import sys
import tempfile

from tables import generate

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'research/s29/stripes'))
from bridge import Host, ORG, archive, build, rgb_capture
from stripes import W,H,SIZES,SOI,EOI,parse,need,merge,interval,digest
from validation import scanner

Sink=C.CFUNCTYPE(C.c_int,C.c_void_p,C.c_void_p,C.c_uint)


def sample(frame):
    card=ORG/'s29a-field/card'
    if frame<3178:
        return archive(frame)
    need(3178<=frame<=3182,'unknown frame')
    name=f'100CANON/IMG_{frame}.JPG'
    src=(card/'ML/FILM/BACKUP'/name).read_bytes()
    ref=(card/'DCIM'/name).read_bytes()
    stock=(card/'ML/FILM/01.BIN').read_bytes()
    baseline=json.loads((ORG/'s29a-field/exact.json').read_bytes())
    rec,=[x for x in baseline['frames'] if x['number']==frame]
    need(rec['source']==digest(src) and rec['dcim']==digest(ref),'JPEG mismatch')
    need(digest(stock)==baseline['recipe'] and
         digest((ROOT/'build/700D.115-s28/ML/FILM/JSTREAM.MO').read_bytes())==baseline['module'],
         'release module or stock mismatch')
    return 28,src,ref,stock


def compile_test(tmp):
    profile=parse(sample(3178)[2]).core
    generate(profile,tmp/'profile.h')
    flags=['-std=c11','-Wall','-Wextra','-Werror','-I.', '-O3']
    def call(cmd):
        subprocess.run(cmd,env=dict(os.environ,TMPDIR=str(tmp)),cwd=tmp,check=True)
    call(['gcc',*flags,'-fPIC','-shared','-fsanitize=undefined','-fno-sanitize-recover=all',
          HERE/'stitch.c','-o','stitch.so'])
    call(['arm-none-eabi-gcc',*flags,'-mcpu=arm946e-s','-marm','-mfloat-abi=soft',
          '-ffreestanding','-fno-builtin','-fstack-usage','-c',HERE/'stitch.c','-o','stitch.o'])
    call(['arm-none-eabi-gcc','-nostdlib','-Wl,-Ttext=0x10000,-est_start','-o','stitch.elf','stitch.o'])
    build(tmp)
    scanner(tmp)


class Join:
    def __init__(self,tmp,rows,limit=None):
        self.so=lib=C.CDLL(str(tmp/'stitch.so'))
        lib.st_start.argtypes=[C.c_void_p,C.c_uint,Sink,C.c_void_p]
        lib.st_band.argtypes=[C.c_void_p,C.c_uint,C.c_void_p,C.c_uint]
        lib.st_band_trusted.argtypes=[C.c_void_p,C.c_uint,C.c_void_p,C.c_uint,C.c_void_p]
        lib.st_finish.argtypes=[C.c_void_p]
        self.out=bytearray()
        self.ctx=C.create_string_buffer(lib.st_size()+32)
        self.ctx[-32:]=bytes([0x67])*32
        def emit(_arg,p,size):
            if size>1024 or not size or (limit is not None and len(self.out)+size>limit):
                return 0
            self.out.extend(C.string_at(p,size))
            return 1
        self.sink=Sink(emit)
        self.open=bool(lib.st_start(self.ctx,rows,self.sink,None))

    def band(self,index,b):
        return bool(self.so.st_band(self.ctx,index,b,len(b)))

    def fast(self,index,b,tail):
        need(len(tail)==256,'last MCU')
        return self.so.st_band_trusted(self.ctx,index,b,len(b),tail)

    def finish(self):
        result=bool(self.so.st_finish(self.ctx))
        need(self.ctx[-32:]==bytes([0x67])*32,'stitch overrun')
        return result


def probe(tmp):
    host=Host(tmp)
    white=host.encode(bytes([128,255,128,255])*(W*8//2),8)
    dark=host.encode(bytes([128,0,128,0])*(W*8//2),8)
    code=Join(tmp,8)
    need(code.open,'start')
    for i in range(H//8):
        need(code.band(i,white if i&1 else dark),'black / white')
    need(code.finish(),'finish')
    full=host.encode((bytes([128,0,128,0])*(W*8//2)+bytes([128,255,128,255])*(W*8//2))*(H//16),H)
    need(SOI+code.out==full,'high contrast predictor correction')
    need(not code.finish() and not code.band(0,white),'stale state')
    print('PASS alternating black/white boundaries exactly reproduced',file=sys.stderr,flush=True)
    return host


def tail(packed):
    end=len(packed)
    return b''.join(packed[n-32:n] for n in range(end-7*W*2,end+1,W*2))


def run(args):
    tmp,frame=args
    host=Host(tmp)
    scan=C.CDLL(str(tmp/'crscan.so')).scan
    scan.argtypes=[C.c_void_p,C.c_uint]
    version,source,reference,stock=sample(frame)
    orig=parse(source)
    template=parse(reference)
    need(orig.h==template.h==H and not orig.dri and not template.dri,'expected no restarts')
    need(orig.ht==template.ht and orig.q!=template.q,'camera / Studio table differences')
    rgb=rgb_capture(tmp,version,source,reference,stock)
    prefix=SOI+template.meta
    need(prefix+host.encode(rgb,H,False)[2:]==reference,'ARM to host RGB')
    details=[]
    for rows in SIZES:
        byte_counts=[]
        join,fast=Join(tmp,rows),Join(tmp,rows)
        need(join.open and fast.open,'join start')
        paths=[]
        def strips():
            stride=W*rows*3
            for i in range(H//rows):
                packed=host.pack(rgb[i*stride:(i+1)*stride])
                band=host.encode(packed,rows)
                byte_counts.append(len(band))
                need(join.band(i,band),f'band {i} of height {rows}')
                paths.append(fast.fast(i,band,tail(packed)))
                need(paths[-1]>0 and fast.out==join.out,f'trusted strip {i} height {rows}')
                yield i,band
        restarted=b''.join(merge(template,rows,strips()))
        need(join.finish() and fast.finish() and join.out==fast.out,'join finish')
        result=prefix+join.out
        need(result==reference,'reconstructed bytes')
        need(scan(result,len(result))==len(prefix) and not scan(restarted,len(restarted)),'CR2 gate')
        need(host.compare(reference,result)==host.compare(reference,restarted)==0,'RGB')
        need(restarted==prefix+host.encode(rgb,H,False,interval(rows))[2:],'restart reference')
        profile=parse(result)
        need(profile.dri==profile.rst==0 and profile.q==template.q and
             profile.ht==template.ht and profile.meta==template.meta,'output tables')
        details.append(dict(rows=rows,count=len(byte_counts),largest_band=max(byte_counts),
                            independent_total=sum(byte_counts),dri_bytes=len(restarted),
                            continuous_bytes=len(result),dri_sha256=digest(restarted),
                            continuous_sha256=digest(result),dri_cr_scan=False,continuous_cr_scan=True,
                            trusted_exact=True,fast=paths.count(2),fallback=paths.count(1),
                            dri_rgb_diff=0,continuous_rgb_diff=0,continuous_exact=True))
    print('PASS',frame,'4 exact continuous, 4 DRI controls, RGB and CR2 gate',file=sys.stderr,flush=True)
    return dict(frame=frame,base=orig.info(),reference=template.info(),reference_sha256=digest(reference),
                arm_replay_exact=True,checks=details)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('frames',nargs='*',type=int,default=list(range(3178,3183)))
    p.add_argument('--jobs',type=int,choices=(1,2,3),default=2)
    p.add_argument('--smoke',action='store_true')
    args=p.parse_args()
    if not __debug__: raise RuntimeError('Python assertions required')
    with tempfile.TemporaryDirectory(dir=HERE,prefix='offline-') as tmp:
        tmp=Path(tmp)
        compile_test(tmp)
        probe(tmp)
        if not args.smoke:
            with ProcessPoolExecutor(max_workers=args.jobs) as workers:
                report=list(workers.map(run,[(tmp,f) for f in args.frames]))
            print(json.dumps(report,indent=2))
