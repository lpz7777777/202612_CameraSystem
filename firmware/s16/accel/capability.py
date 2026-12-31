#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only evidence for 700D.115 build, JPEG type, JP51 model and MO size."""
from pathlib import Path
from elftools.elf.elffile import ELFFile
import argparse
import hashlib
import re
import struct
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]
HOME=Path.home()
WORK=HOME/"ml700d-work"
QEMU=HOME/"ml700d-qemu/qemu-studio"


def frame(path):
    """Skip metadata and embedded JPEGs, stop at the first outer SOF."""
    with path.open("rb") as f:
        assert f.read(2)==b"\xff\xd8"
        for i in range(256):
            assert f.read(1)==b"\xff"
            m=f.read(1)
            while m==b"\xff":
                m=f.read(1)
            assert m and m[0] not in (0xda,0xd9)
            n,=struct.unpack(">H",f.read(2))
            assert n>=2
            if m[0] in range(0xc0,0xd0) and m[0] not in (0xc4,0xc8,0xcc):
                body=f.read(n-2)
                assert m==b"\xc0" and len(body)==15
                b,h,w,c=struct.unpack_from(">BHHB",body)
                sampling=tuple((v>>4,v&15) for v in body[7::3])
                assert (b,w,h,c,sampling)==(8,5184,3456,3,((2,1),(1,1),(1,1)))
                print(path.name,"SOF0",b,"bits",w,h,"sampling",sampling)
                return
            f.seek(n-2,1)
    raise ValueError("No outer frame header")


def code(s):
    return re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"', ' ',s,flags=re.S)


def examine(ml,symbols):
    stubs=(ml/"platform/700D.115/stubs.S").read_text()
    assert "ENCODE_StartEncodeJpeg" in stubs and "ENCODE_StartEncodeJpeg" not in code(stubs)
    assert not re.search("jpe?g|jpcore|jp51|lossless",code(stubs),re.I)
    assert not any(re.search("jpe?g|jpcore|jp51|lossless",s,re.I) for s in symbols)
    print("No named JPEG / JP51 exports in",len(symbols),"symbols. Encode stub is commented.")
    raw=(ml/"modules/silent/lossless.c").read_text()
    assert raw.count('is_camera("700D", "1.1.5")')>=2
    for token in ("lossless_compress_raw(","lossless_decompress_raw(","Setup_DecodeLosslessRawPath"):
        assert token in code(raw)
    print("700D.115 lossless.c contains RAW encode and RAW decode")
    engine=(QEMU/"hw/eos/engine.c").read_text()
    part=engine.split("unsigned int eos_handle_jpcore(",1)[1].split(
        "unsigned int eos_handle_head(",1)[0]
    calls=set(re.findall(r"\b([A-Za-z_]\w*)\s*\(",code(part)))
    assert '"JP51"' in part and calls=={"switch","if","eos_trigger_int","rand","strcmp","io_log"},calls
    rev=subprocess.check_output(["git","-C",str(QEMU),"rev-parse","HEAD"],text=True).strip()
    print("QEMU",rev,"jpcore handler calls",sorted(calls))


def module(path,ml,symbols,require_new):
    with path.open("rb") as stream:
        elf=ELFFile(stream)
        assert elf.header.e_machine=="EM_ARM" and elf.header.e_type=="ET_REL"
        syms=list(elf.get_section_by_name(".symtab").iter_symbols())
        imports={s.name for s in syms if s.entry.st_shndx=="SHN_UNDEF" and s.name}
        assert imports<=symbols and imports<={
            "__aeabi_idiv","__aeabi_idivmod","__aeabi_uidiv","__aeabi_uidivmod",
            "memcpy","memset","memcmp","strncpy"},imports
        print("JSTREAM external references",sorted(imports))
        names={s.name for s in syms if s.entry.st_info.bind=="STB_GLOBAL"}
        if require_new:
            assert {"js_tile_open","js_detail_open","js_detail_skip"}<=names
        alloc=[s.data_size for s in elf.iter_sections() if s.header.sh_flags&2]
        rel=[s.num_relocations() for s in elf.iter_sections() if s.header.sh_type=="SHT_REL"]
        assert rel and not any(s.header.sh_type=="SHT_RELA" for s in elf.iter_sections())
        # Pessimistically budget one ARM jump slot for *every* relocation,
        # including non-branch types. This estimate excludes TCC scratch.
        tcc=ml/"platform/700D.115/build/tcc"
        assert "extra_ram + 10240" in (tcc/"tccrun.c").read_text()
        assert "define JMP_TABLE_ENTRY_SIZE 8" in (tcc/"tccelf.c").read_text()
        assert "bytes>192*1024" in (ml/"src/lab_loader.inc").read_text()
        estimate=sum((s+15)&~15 for s in alloc)+16+sum(10240+8*n for n in rel)
        assert estimate<192*1024
        print("MO file",path.stat().st_size,"alloc",sum(alloc),"relocations",rel,
              "TCC image estimate",estimate,"of",192*1024)
        print("SHA256",hashlib.sha256(path.read_bytes()).hexdigest())


if __name__=="__main__":
    if not __debug__:
        sys.exit("Use Python without -O to perform checks")
    parser=argparse.ArgumentParser()
    parser.add_argument("--release",choices=["s15a","s16"],default="s15a")
    parser.add_argument("--candidate",type=Path,help="S16 MO with reference symbols")
    args=parser.parse_args()
    ml=Path((WORK/(args.release+".path")).read_text().strip())
    data=ROOT/("build/700D.115-"+args.release)/"ML"
    sym={s.split()[-1] for s in (data/"modules/700D_115.sym").read_text().splitlines() if s.strip()}
    examine(ml,sym)
    frame(ROOT/"private/backups/before-s15a-20261221-034821/ML/FILM/BACKUP/100CANON/IMG_3089.JPG")
    frame(ROOT/"private/camera/s15-new/DCIM/100CANON/IMG_3089.JPG")
    module(args.candidate or data/"FILM/JSTREAM.MO",ml,sym,args.release=="s16" or args.candidate)
