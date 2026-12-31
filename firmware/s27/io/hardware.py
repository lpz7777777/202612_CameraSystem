#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only local 700D.115 evidence. No hardware or ROM accesses."""
import hashlib
from pathlib import Path
import re
import struct
import sys
from elftools.elf.elffile import ELFFile

root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'firmware/s16/accel'))
from capability import examine, module, QEMU, WORK, code


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def jpeg(data):
    if data[:2]!=b'\xff\xd8' or data[-2:]!=b'\xff\xd9':
        raise ValueError("Not a complete JPEG")
    pos=2
    scan=None
    dqt=[]
    sof=None
    while pos+4<len(data):
        if data[pos]!=255:
            raise ValueError("Expected a JPEG marker")
        start=pos
        while data[pos]==255: pos+=1
        mark=data[pos]
        n=int.from_bytes(data[pos+1:pos+3],'big')
        end=pos+1+n
        if n<2 or end>len(data):
            raise ValueError("Invalid JPEG header")
        body=data[pos+3:end]
        pos=end
        if not (224<=mark<=239) and scan is None:
            scan=start
        if mark==0xdb:
            dqt.append(body)
        if 0xc0<=mark<=0xcf and mark not in (0xc4,0xc8,0xcc):
            assert sof is None
            bits,h,w,nc=struct.unpack_from(">BHHB",body)
            sampling=tuple(body[7::3])
            assert len(sampling)==nc
            sof=(mark,bits,w,h,sampling)
        if mark==0xda:
            assert scan and sof
            return sof,hashlib.sha256(b''.join(dqt)).hexdigest(),data[scan:]
    raise ValueError("No outer scan")


def photos():
    card=root/'private/organization/s24-field/card'
    for n in range(3145,3150):
        old=card/'ML/FILM/BACKUP/100CANON'/f'IMG_{n}.JPG'
        out=card/'DCIM/100CANON'/old.name
        src,sq,_=jpeg(old.read_bytes())
        dst,dq,scan=jpeg(out.read_bytes())
        assert src==dst==(0xc0,8,5184,3456,(0x21,0x11,0x11))
        raw=out.with_suffix('.CR2').read_bytes()
        offset=int.from_bytes(raw[98:102],'little')
        length=int.from_bytes(raw[122:126],'little')
        preview=raw[offset:offset+length]
        assert preview==b'\xff\xd8'+scan and jpeg(preview)[:2]==(dst,dq)
        sensor=int.from_bytes(raw[71818:71822],'little')
        raw_sof,_,_=jpeg(raw[sensor:])
        assert raw_sof==(0xc3,14,2640,3528,(0x11,0x11))
        print(f'PASS {n}: base / output / CR2 preview SOF0 8b 5184x3456 4:2:2, '
              f'DQT {sq[:12]} -> {dq[:12]}, preview scan identical, RAW SOF3 14b')


def main():
    if not __debug__: raise SystemExit("Do not disable checks with -O")
    tree=Path((WORK/'s27.path').read_text().strip())
    binary=tree/'platform/700D.115/build'
    release=root/'build/700D.115-s27'
    sym=release/'ML/modules/700D_115.sym'
    stream=release/'ML/FILM/JSTREAM.MO'
    for source,product in [(binary/'autoexec.bin',release/'autoexec.bin'),
                           (binary/'zip/ML/modules/700D_115.sym',sym),
                           (binary/'jstream.o',stream)]:
        assert digest(source)==digest(product)
        print(product.name,digest(product))
    exported={s.split()[-1] for s in sym.read_text().splitlines() if s.strip()}
    assert {'LockEngineResources','UnLockEngineResources','StartEDmac'}<=exported
    examine(tree,exported)
    for name in ('platform/700D.115/stubs.S','modules/silent/lossless.c'):
        print(name,digest(tree/name))
    print('QEMU engine.c',digest(QEMU/'hw/eos/engine.c'))
    raw=code((tree/'modules/silent/lossless.c').read_text())
    assert 'TTL_SetArgs(0, &TTL_Args, 0)' in raw and '* 14/8' in raw
    assert 'decode_opts.ysize_raw = height' in raw and 'Setup_DecodeLosslessRawPath(' in raw
    with (binary/'magiclantern').open('rb') as f:
        table=ELFFile(f).get_section_by_name('.symtab')
        public={s.name for s in table.iter_symbols()
                if s.entry.st_info.bind in ('STB_GLOBAL','STB_WEAK') and s.name}
        hits=[s for s in public if re.search('jpe?g|JP51|JPCORE|lossless',s,re.I)]
        assert not hits,hits
        print('PASS',len(public),'linked external names, no named JPEG / JP51 / lossless service')
    module(stream,tree,exported,False)
    with stream.open('rb') as f:
        syms={s.name for s in ELFFile(f).get_section_by_name('.symtab').iter_symbols()
              if s.entry.st_shndx!='SHN_UNDEF'}
        required={'js_open','js_read','js_write','js_finish','js_thumbnail','js_thumbnail_read',
                  'jpeg_read_scanlines','jpeg_write_scanlines','jinit_huff_decoder','jinit_huff_encoder'}
        assert not required-syms,required-syms
        print("PASS software scanline and thumbnail interfaces",sorted(required))
    photos()
    print('No validated independent color JPEG hardware interface found in this port and simulator.')


if __name__=='__main__':
    main()
