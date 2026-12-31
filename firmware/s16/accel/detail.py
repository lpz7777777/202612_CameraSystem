#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test 1:1 decode and embedded thumbnail against the original stream API."""
import struct
import sys
import subprocess
import shutil
import ctypes as ct
import unicorn as u
from io import BytesIO
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"firmware/s11/jpeg/tests"))
from arm import Arm, ARENA, ROW, READ, WRITE, DIMS
sys.path.insert(0,str(ROOT/"firmware/s15/jpeg/tests"))
from regression import fixtures

SIZE=128*1024
GUARD=b"x"*32


def stream(a, data, length=SIZE):
    a.out, a.src, a.short = BytesIO(), BytesIO(data), False
    a.uc.mem_write(ARENA+length,GUARD)
    a.uc.mem_write(ROW+57600,GUARD)


def check(a, length=SIZE):
    assert not a.out.tell() and a.uc.mem_read(ARENA+length,len(GUARD)) == GUARD
    assert a.uc.mem_read(ROW+57600,len(GUARD)) == GUARD
    return length - struct.unpack("<I",a.uc.mem_read(ARENA+4,4))[0]

def synthetic(old,new):
    try:
        import PIL
        python=sys.executable
    except ImportError:
        python=shutil.which('python.exe')
    raw=subprocess.check_output([python,'-B','-c',fixtures])
    n=0
    while raw:
        length,=struct.unpack_from('<I',raw)
        src=raw[4:4+length]
        raw=raw[4+length:]
        size=512*1024
        stream(old,src,size)
        assert old.call("js_open",ARENA,size,READ,WRITE,0,DIMS,DIMS+4)
        w,h=struct.unpack("<II",old.uc.mem_read(DIMS,8))
        rows=[]
        for y in range(h):
            assert old.call("js_read",ARENA,ROW)
            rows.append(old.uc.mem_read(ROW,w*3))
        for first in sorted({0,h//2,h-1}):
            stream(new,src,size)
            assert new.call("js_detail_open",ARENA,size,READ,0,DIMS,DIMS+4)
            assert not new.call("js_detail_skip",ARENA,h)
            assert new.call("js_detail_skip",ARENA,first)
            for row in rows[first:]:
                assert new.call("js_read",ARENA,ROW)
                assert new.uc.mem_read(ROW,w*3)==row
            assert new.call("js_finish",ARENA)
            check(new,size)
            n+=1
    print("PASS",n,"synthetic detail crops incl. odd sizes and 4:4:4/4:2:2/4:2:0",flush=True)


def test(tmp):
    old=Arm(str(tmp/"s14.elf"))
    synthetic(old,Arm(str(tmp/"s15.elf")))
    new=Arm(str(tmp/"s15.elf"))
    probe=ct.CDLL(str(tmp/"count.so"))
    total=ct.c_uint64()
    hook=ct.c_size_t()
    assert not u.unicorn._uc.uc_hook_add(new.uc._uch,ct.byref(hook),u.UC_HOOK_BLOCK,
        probe.count,ct.cast(ct.byref(total),ct.c_void_p),ct.c_uint64(1),ct.c_uint64(0))
    imgs=[ROOT/"private/camera"/group/"DCIM/100CANON"/("IMG_%04d.JPG"%n)
          for group,n in (("s14-new",3088),("s15-new",3089),
                          ("s15a-new",3090),("s15a-new",3091))]
    for f in imgs:
        if not f.is_file():
            if f.name=="IMG_3089.JPG": raise FileNotFoundError(f)
            continue
        data=f.read_bytes()
        stream(old,data,256*1024)
        assert old.call("js_open",ARENA,256*1024,READ,WRITE,0,DIMS,DIMS+4)
        assert old.call("js_thumbnail_read",ARENA,ROW)
        expected=old.uc.mem_read(ROW,57600)
        stream(new,data)
        assert new.call("js_tile_open",ARENA,SIZE,READ,0,ROW)
        assert new.uc.mem_read(ROW,57600)==expected
        used=check(new)
        print(f.name,"tile retained",used,"input",new.src.tell(),flush=True)
        for invalid in (b"",data[:130],data[:1024],data[:5000]):
            stream(new,invalid)
            assert not new.call("js_tile_open",ARENA,SIZE,READ,0,ROW)
            check(new)
        stream(new,data)
        assert new.call("js_detail_open",ARENA,SIZE,READ,0,DIMS,DIMS+4)
        w,h=struct.unpack("<II",new.uc.mem_read(DIMS,8))
        assert (w,h)==(5184,3456)
        rows=h if f.name=="IMG_3089.JPG" else 48
        first, height=1512,432
        crop=[]
        total.value=0
        for y in range(rows):
            assert new.call("js_read",ARENA,ROW)
            assert old.call("js_read",ARENA,ROW)
            assert new.uc.mem_read(ROW,w*3)==old.uc.mem_read(ROW,w*3)
            if first<=y<first+height:
                crop.append(new.uc.mem_read(ROW,w*3))
                normal=total.value
        if rows==h: assert new.call("js_finish",ARENA)
        print(f.name,"detail bytes",check(new),"matching RGB rows",rows,flush=True)
        check(old,256*1024)
        if rows==h:
            stream(new,data)
            assert new.call("js_detail_open",ARENA,SIZE,READ,0,DIMS,DIMS+4)
            total.value=0
            for y in list(range(0,first,64))+[first]:
                assert new.call("js_detail_skip",ARENA,y)
            assert not new.call("js_detail_skip",ARENA,first-1)
            for row in crop:
                assert new.call("js_read",ARENA,ROW)
                assert new.uc.mem_read(ROW,w*3)==row
            check(new)
            print("detail crop",first,height,"instructions", normal,total.value,
                  "reduction %.2f%%"%(100-100*total.value/normal),flush=True)
            assert total.value<normal
            stream(new,data[:65536])
            assert new.call("js_detail_open",ARENA,SIZE,READ,0,DIMS,DIMS+4)
            assert not new.call("js_detail_skip",ARENA,first)
            check(new)
        stream(new,data,65536)
        assert not new.call("js_detail_open",ARENA,65536,READ,0,DIMS,DIMS+4)
        check(new,65536)
    print("PASS tiles and 1:1 scanlines; no writes, error handling and canaries")


if __name__=="__main__":
    test(Path(sys.argv[1]))
