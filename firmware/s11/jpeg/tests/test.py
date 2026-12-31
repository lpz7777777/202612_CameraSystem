#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the exact stream API with an independent JPEG encoder/decoder."""
import ctypes as ct
import os
from io import BytesIO
from pathlib import Path
import re
import struct
import sys
from time import perf_counter
from PIL import Image, JpegImagePlugin

HERE = Path(__file__).resolve().parent
hdr = (HERE.parent/'jstream.h').read_text()
SIZE = int(re.search(r'#define JS_ARENA_BYTES \((\d+)u \* 1024u\)', hdr)[1])*1024
PSIZE = int(re.search(r'#define JS_PREVIEW_BYTES \((\d+)u \* 1024u\)', hdr)[1])*1024
CB = ct.CFUNCTYPE(ct.c_int, ct.c_void_p, ct.c_void_p, ct.c_uint)
CANARY = b'\xb4'*16
ICC = b'studio-test'*1200

def canon_fixture():
    # Synthetic TIFF directory topology, not a copy of camera metadata.
    le = lambda fmt, *args: struct.pack('<'+fmt, *args)
    tag = lambda *args: le('HHII', *args)
    with Image.open(BytesIO(sample(160,120,1))) as src:
        b = BytesIO()
        src.save(b, 'JPEG', quality=93, subsampling=1)
        thumb = b.getvalue()
    # IFD0, Exif subdirectory, opaque maker note, IFD1, two rationals.
    exif = (b'II*\0'+le('I',8)+le('H',1)+tag(0x8769,4,1,26)+le('I',60)+
            le('H',1)+tag(0x927c,7,16,44)+le('I',0)+bytes(range(16))+
            le('H',6)+tag(0x103,3,1,6)+tag(0x11a,5,1,138)+
            tag(0x11b,5,1,146)+tag(0x128,3,1,2)+tag(0x201,4,1,154)+
            tag(0x202,4,1,len(thumb))+le('I',0)+le('IIII',72,1,72,1))
    assert len(exif)==154
    exif = b'Exif\0\0'+exif+thumb+b'\0'
    raw = BytesIO()
    with Image.open(BytesIO(sample(157,143,1))) as src:
        src.save(raw,'JPEG',quality=94,subsampling=1,exif=exif)
    jpeg = raw.getvalue()
    assert jpeg[2:4]==b'\xff\xe0'
    return jpeg[:2]+jpeg[4+int.from_bytes(jpeg[4:6],'big'):]


def verify_thumbnail(original, output):
    assert original[:6] == output[:6] and output[2:4] == b'\xff\xe1'
    a,b = (Image.open(BytesIO(j)) for j in (original,output))
    assert a.applist[1:]==b.applist[1:]
    assert a.size==b.size and JpegImagePlugin.get_sampling(b)==1
    old, new = (p.info['exif'][6:] for p in (a,b))
    assert len(old)==len(new)
    u16 = lambda off: struct.unpack_from('<H',old,off)[0]
    u32 = lambda off: struct.unpack_from('<I',old,off)[0]
    off = u32(4)
    ifd = u32(off+2+12*u16(off))
    tags = {u16(ifd+2+i*12): ifd+10+i*12 for i in range(u16(ifd))}
    start, length = u32(tags[0x201]), tags[0x202]
    used = struct.unpack_from('<I',new,length)[0]
    assert 0<used<=u32(length)
    assert old[:length]==new[:length] and old[length+4:start]==new[length+4:start]
    assert not any(new[start+used:start+u32(length)])
    assert old[start+u32(length):]==new[start+u32(length):]
    result = Image.open(BytesIO(new[start:start+used]))
    assert result.size==(160,120) and JpegImagePlugin.get_sampling(result)==1
    assert result.getpixel((80,60))==(110,110,110)
    b.load()


def sample(width, height, subsampling, progressive=False, exif_kb=30):
    p = bytearray()
    for x in range(width):
        p.extend((x*3%255, x*2%255, x%255))
    q = bytes(255-v for v in p)
    rows = [bytes(p)*16, q*16]
    rgb = b''.join(rows[i%2] for i in range((height+15)//16))[:width*height*3]
    im = Image.frombytes('RGB', (width, height), rgb)
    exif = Image.Exif()
    exif[274] = 6
    exif[37510] = b'X'*(exif_kb*1024)
    out = BytesIO()
    im.save(out, 'JPEG', quality=94, subsampling=subsampling, exif=exif,
            icc_profile=ICC, progressive=progressive)
    return out.getvalue()


class Native:
    def __init__(self, path):
        self.lib = ct.CDLL(str(Path(path).resolve()))
        self.arena = ct.create_string_buffer(SIZE+16)
        ct.memmove(ct.addressof(self.arena)+SIZE, CANARY, 16)
        self.size = SIZE

    def preview(self, src):
        arena = ct.create_string_buffer(PSIZE+16)
        ct.memmove(ct.addressof(arena)+PSIZE, CANARY, 16)
        inp, out = BytesIO(src), BytesIO()
        @CB
        def read(_, ptr, n):
            b = inp.read(n)
            ct.memmove(ptr, b, len(b))
            return len(b)
        w, h = ct.c_uint(), ct.c_uint()
        try:
            if not self.lib.js_preview_open(arena, PSIZE, read, None, ct.byref(w), ct.byref(h)):
                return None
            line = ct.create_string_buffer(3*w.value)
            for _ in range(h.value):
                if not self.lib.js_read(arena, line):
                    return None
                out.write(line.raw)
            if not self.lib.js_finish(arena):
                return None
            self.pused = self.lib.js_used(arena)
            return (w.value, h.value), out.getvalue()
        finally:
            assert ct.string_at(ct.addressof(arena)+PSIZE, 16) == CANARY

    def process(self, src, chunk=8192, short=False, delay=2, thumb=False):
        arena = self.arena
        inp, out = BytesIO(src), BytesIO()
        @CB
        def read(_, ptr, n):
            b = inp.read(min(n, chunk))
            ct.memmove(ptr, b, len(b))
            return len(b)

        @CB
        def write(_, ptr, n):
            if short:
                return n-1
            return out.write(ct.string_at(ptr, n))

        w, h = ct.c_uint(), ct.c_uint()
        try:
            if not self.lib.js_open(arena, self.size, read, write, None,
                                    ct.byref(w), ct.byref(h)):
                return None
            assert out.tell() == 0
            if thumb:
                buf = ct.create_string_buffer(160*120*3)
                if not self.lib.js_thumbnail_read(arena,buf):
                    return None
                assert any(buf.raw)
                ct.memset(buf, 110, len(buf))
                if not self.lib.js_thumbnail(arena,buf,160,120,480):
                    return None
                assert out.tell() == 0
            lines = [ct.create_string_buffer(3*w.value) for _ in range(delay+1)]
            for i in range(h.value+delay):
                if i < h.value and not self.lib.js_read(arena, lines[i % len(lines)]):
                    return None
                if i >= delay:
                    line = lines[(i-delay) % len(lines)]
                    if not self.lib.js_write(arena, line):
                        return None
            if not self.lib.js_finish(arena):
                return None
            self.used = self.lib.js_used(arena)
            return out.getvalue()
        finally:
            assert ct.string_at(ct.addressof(arena)+SIZE, 16) == CANARY


def validate(src, out):
    assert out and out.endswith(b'\xff\xd9')
    orig, dest = (Image.open(BytesIO(j)) for j in (src, out))
    assert orig.size == dest.size
    assert JpegImagePlugin.get_sampling(orig) == JpegImagePlugin.get_sampling(dest)
    assert orig.info['exif'] == dest.info['exif']
    assert dest.getexif()[274] == 6
    assert dest.info['icc_profile'] == ICC
    assert orig.info['icc_profile'] == ICC
    orig.load()
    dest.load()
    for x in range(4, orig.width-4, 54):
        for y in range(4, orig.height-4, 48):
            a, b = orig.getpixel((x,y)), dest.getpixel((x,y))
            assert max(abs(p-q) for p,q in zip(a,b)) <= 25, (x,y,a,b)


def test_native(native):
    print('Native host test, memory budget', SIZE)
    for wh in [(5184,3456), (173,127), (1,1)]:
        for subsampling in [1,2,0]:
            src = sample(*wh, subsampling, exif_kb=60)
            before = perf_counter()
            preview = native.preview(src)
            delta = perf_counter()-before
            assert preview and preview[0] == tuple((dim+7)//8 for dim in wh)
            assert len(preview[1]) == preview[0][0]*preview[0][1]*3
            print('preview',preview[0],'used', native.pused, 'time_ms',round(1000*delta,1))
            result = native.process(src, chunk=713)
            print(wh, ['4:4:4','4:2:2','4:2:0'][subsampling], 'input',len(src),
                  'output', len(result or b''), 'used', getattr(native,'used',None), flush=True)
            validate(src, result)

    src = sample(144,97,1)
    oversized = sample(5185,8,1)
    progressive = sample(144,97,1,True)
    too_many = src[:2] + (b'\xff\xe1\xff\xff' + b'X'*65533)*17 + src[2:]
    for bad in [b'', b'abcd', src[:-2], src[:len(src)//2], oversized, progressive, too_many]:
        assert native.process(bad) is None
        if bad is not too_many:
            assert native.preview(bad) is None
    assert native.process(src, short=True) is None
    native.size -= 1
    assert native.process(src) is None
    native.size += 1
    validate(src, native.process(src, chunk=7))
    assert native.process(src,thumb=True) is None
    fixture = canon_fixture()
    verify_thumbnail(fixture, native.process(fixture,thumb=True))
    # Truncated/out-of-range thumbnail, overflowed maker note, and bogus IFD.
    for offset in [4,22,32,36,40,60,118,130]:
        bad = bytearray(fixture)
        bad[12+offset:16+offset] = b'\xff'*4
        assert native.process(bytes(bad),thumb=True) is None, offset
    if (path := os.getenv('CANON_SAMPLE')):
        src = Path(path).read_bytes()
        verify_thumbnail(src, native.process(src,thumb=True))
        print('Optional local EOS JPEG and IFD1 verified in memory.')
    print('Native success, malformed inputs, callback failures and reuse OK.')

if __name__ == '__main__':
    native = Native(sys.argv[1])
    test_native(native)
    if len(sys.argv) > 2:
        from arm import test_arm
        test_arm(native, sys.argv[2], SIZE, PSIZE, sample, canon_fixture())
