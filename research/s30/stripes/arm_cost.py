#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Estimate entropy join cost in ARM instruction slots. Entirely offline."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
import ctypes as C
import subprocess
import os
import sys
import tempfile
from experiment import HERE,ROOT,Host,compile_test,sample,tail,W,H,need,parse,SOI,ORG
sys.path[:0]=[str(ROOT/'firmware/s11/jpeg/tests'),str(ORG)]
from arm import Arm,ARENA,WRITE,STACK
import diagnose_s12_jpeg as tests
import unicorn.unicorn as un
from unicorn import UC_HOOK_BLOCK


def trace(arm,tmp):
    arm.lib=C.CDLL(str(tmp/'total.so'))
    buf=(C.c_uint64*1)()
    arm.hook=un.uc_hook_h()
    need(un._uc.uc_hook_add(arm.uc._uch,C.byref(arm.hook),UC_HOOK_BLOCK,arm.lib.count,
                           C.byref(buf),0x10000,0x7ffff)==0,'hook')
    return buf


def reference(tmp,frame):
    tests.LUT_ID=1
    _,src,ref,stock=sample(frame)
    pixels=bytearray()
    class Capture(Arm):
        def call(self,name,*args):
            measured=name in ('js_write','js_finish')
            if name=='js_write':
                pixels.extend(self.uc.mem_read(args[1],W*3))
            if measured:
                before=sum(self.totals)
            value=super().call(name,*args)
            if measured:
                after=sum(self.totals)
                self.slots+=after-before
            return value
    t=tests.Target.__new__(tests.Target)
    t.size=256*1024
    t.a=arm=Capture(tmp/'s28.elf')
    arm.uc.mem_map(t.WORK,0x200000)
    arm.totals=trace(arm,tmp)
    arm.slots=0
    with redirect_stdout(StringIO()):
        t.run(src,stock,ref)
    need(arm.out.getvalue()==ref and len(pixels)==W*H*3,'reference')
    print('PASS',frame,'full ARM replay exact, image pipeline slots',sum(arm.totals),
          'js_write + js_finish slots',arm.slots,flush=True)
    return ref,bytes(pixels)


def run(tmp):
    compile_test(tmp)
    subprocess.run(['gcc','-O3','-shared','-fPIC','-x','c','-','-o','total.so'],
        input='#include <stdint.h>\nvoid count(void *u,uint64_t a,uint32_t n,uint64_t *v){*v+=n/4;}',
        cwd=tmp,text=True,env=dict(os.environ,TMPDIR=str(tmp)),check=True)
    host=Host(tmp)
    ref,rgb=reference(tmp,3178)
    for trusted in (False,True):
        arm=Arm(tmp/'stitch.elf')
        totals=trace(arm,tmp)
        size=arm.call('st_size')
        arm.short=0
        arm.out=BytesIO()
        canary=bytes([0xb7])*32
        arm.uc.mem_write(ARENA+size,canary)
        need(arm.call('st_start',ARENA,8,WRITE,0)==1,'ARM start')
        fast=0
        buf=ARENA+4096
        stride=W*3*8
        for j in range(H//8):
            packed=host.pack(rgb[j*stride:(j+1)*stride])
            jpeg=host.encode(packed,8)
            arm.uc.mem_write(buf,jpeg)
            if trusted:
                arm.uc.mem_write(buf-256,tail(packed))
                rc=arm.call('st_band_trusted',ARENA,j,buf,len(jpeg),buf-256)
                fast+=int(rc==2)
            else:
                rc=arm.call('st_band',ARENA,j,buf,len(jpeg))
            need(rc in (1,2),'ARM strip failure')
        need(arm.call('st_finish',ARENA)==1,'ARM finish')
        need(arm.uc.mem_read(ARENA+size,len(canary))==canary,'ARM state overflow')
        stack=bytes(arm.uc.mem_read(STACK-16384,16384))
        peak=len(stack.lstrip(b'\xa7'))
        need(SOI+parse(ref).meta+arm.out.getvalue()==ref,'ARM output')
        print('PASS ARM',('trusted' if trusted else 'strict'),'all strips exact, fast',fast,
              'state',size,'stack watermark',peak,'slots',sum(totals),flush=True)


if __name__=='__main__':
    if not __debug__:raise RuntimeError('Python assertions required')
    with tempfile.TemporaryDirectory(dir=HERE,prefix='arm-') as folder:
        run(Path(folder))
