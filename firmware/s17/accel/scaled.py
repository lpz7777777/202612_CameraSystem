#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare RGB bytes in the ARM guest before the final LCD resampling."""
import ctypes as ct
from pathlib import Path
import shutil
import struct
import subprocess
import sys

import unicorn as u

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'firmware/s16/accel'))
from detail import Arm, ARENA, DIMS, READ, ROW, stream, check, fixtures, GUARD


def meter(cpu, probe):
    total=ct.c_uint64()
    hook=ct.c_size_t()
    assert not u.unicorn._uc.uc_hook_add(cpu.uc._uch,ct.byref(hook),u.UC_HOOK_BLOCK,
        probe.count,ct.cast(ct.byref(total),ct.c_void_p),ct.c_uint64(1),ct.c_uint64(0))
    return total


def setup(cpu,data,denom,capacity):
    stream(cpu,data,capacity)
    success=cpu.call('js_scaled_open',ARENA,capacity,READ,0,DIMS,DIMS+4,denom)
    check(cpu,capacity)
    if success:
        return struct.unpack('<II',cpu.uc.mem_read(DIMS,8))


def region(cpu,data,d,capacity,left,top,width,height,window):
    w,h=setup(cpu,data,d,capacity)
    assert left+width<=w and top+height<=h
    if 'js_detail_window' in cpu.syms:
        for x,n in ((0,0),(w,1),(w-1,2),(1,0xffffffff)):
            assert not cpu.call('js_detail_window',ARENA,x,n)
        assert bool(cpu.call('js_detail_window',ARENA,left,width))==window
    if top:
        for line in list(range(0,top,64))+[top]:
            assert cpu.call('js_detail_skip',ARENA,line)
        assert not cpu.call('js_detail_skip',ARENA,top-1)
    cpu.uc.mem_write(ROW+w*3,GUARD)
    buf=bytearray()
    for _ in range(height):
        assert cpu.call('js_read',ARENA,ROW)
        buf+=cpu.uc.mem_read(ROW+3*left,width*3)
    if top+height==h:
        assert cpu.call('js_finish',ARENA)
    assert cpu.uc.mem_read(ROW+w*3,len(GUARD))==GUARD
    return buf,check(cpu,capacity)


def real(work):
    probe=ct.CDLL(str(work/'count.so'))
    ref,cam=(Arm(str(work/(name+'.elf'))) for name in ('base','s15'))
    n,m=meter(ref,probe),meter(cam,probe)
    data=(ROOT/'private/camera/s15-new/DCIM/100CANON/IMG_3089.JPG').read_bytes()
    for d in (0,3,7,16,0xffffffff):
        assert not setup(cam,data,d,131072)
    for d in (1,2,4,8):
        assert not setup(cam,data,d,65535)
        assert not setup(cam,data[:160],d,131072)
        assert setup(cam,data[:65536],d,131072)
        assert not cam.call("js_detail_skip",ARENA,240)
    for d,width,height in [(8,648,432),(4,1296,864),(2,1296,864),(1,1296,864),(1,720,480)]:
        left=(5184//d-width)//2
        top=(3456//d-height)//2
        args=(data,d,131072 if d==1 else 65536,left,top,width,height)
        n.value=m.value=0
        expected,_=region(ref,*args,False)
        result,used=region(cam,*args,True)
        assert expected==result and m.value<n.value
        print('PASS 3089',d,(left,top,width,height),'arena',used,
              'ARM slots',n.value,m.value,'change %.2f%%'%(100*m.value/n.value-100))


def synthetic(work):
    try:
        import PIL
        cmd=sys.executable
    except ImportError:
        cmd=shutil.which('python.exe')
    raw=subprocess.check_output([cmd,'-B','-c',fixtures])
    ref,cam=(Arm(str(work/(name+'.elf'))) for name in ('base','s15'))
    count=cases=0
    while raw:
        size,=struct.unpack_from('<I',raw)
        data=raw[4:4+size]
        raw=raw[4+size:]
        is422=(count//3)%3==1
        count+=1
        for d in (1,2,4,8):
            cap=512*1024
            w,h=setup(ref,data,d,cap)
            assert (w,h)==setup(cam,data,d,cap)
            full,_=region(ref,data,d,cap,0,0,w,h,False)
            for x,y in sorted({(0,0),(min(7,w-1),h//2),(w-1,h-1)}):
                rw=w-x if x else max(1,w//2)
                dst,_=region(cam,data,d,cap,x,y,rw,h-y,is422)
                assert dst==b''.join(full[(r*w+x)*3:(r*w+x+rw)*3] for r in range(y,h))
                cases+=1
    print('PASS scaled windows and unsupported-layout fallbacks',count,'files',cases,'cases')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    folder=Path(sys.argv[1])
    real(folder)
    synthetic(folder)
