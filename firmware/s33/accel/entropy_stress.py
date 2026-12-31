#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""All DC differences and AC magnitudes against the independent bit writer."""
from pathlib import Path
import sys
import struct

if not __debug__: raise RuntimeError('Assertions required')
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'firmware/s31/accel'))
from endpoints import Arm, parse, tables, table, expected

def main(d):
    data=(root/'private/organization/s29a-field/card/DCIM/100CANON/IMG_3178.JPG').read_bytes()
    h=tables(parse(data).core)
    a=Arm(d/'s28.elf')
    m=a.uc
    st,src,out,cd,ca=0x80000,0x81000,0x82010,0x83000,0x84000
    guard=b'\x9b'*16
    fallback=0
    for key in (0,1):
        dc,ac=h[key],h[16+key]
        m.mem_write(cd,table(dc,False))
        m.mem_write(ca,table(ac,True))
        for delta in range(-2047,2048):
            block=[delta]+[0]*63
            block[1]=delta if -1023<=delta<=1023 else 1
            count=delta&7
            residue=(delta*971)&((1<<count)-1)
            head=format(residue,'08b')[8-count:]
            full,end=expected(block,dc,ac,head)
            m.mem_write(src,struct.pack('<64h',*block))
            m.mem_write(st,struct.pack('<4I',out,400,residue<<(24-count),count))
            m.mem_write(out-16,guard*27)
            result=a.call('s21_pack',st,src,0,cd,ca)
            if block[1] and len(ac[abs(block[1]).bit_length()])>25:
                assert result==0 and m.mem_read(st,16)==struct.pack('<4I',out,400,residue<<(24-count),count)
                assert m.mem_read(out-16,16)==guard and m.mem_read(out+400,16)==guard
                fallback+=1
                continue
            assert result==1,(key,delta)
            pos,remaining,buf,left=struct.unpack('<4I',m.mem_read(st,16))
            assert pos==out+len(full) and remaining==400-len(full)
            assert left==len(end) and ((buf&0xffffff)>>(24-left))==int(end or '0',2)
            assert m.mem_read(out-16,432)==guard+full+(guard*26)[len(full):]
    print('PASS 8190 entropy cases including',fallback,'overlength fallbacks. Both Huffman tables, full DC and AC amplitude ranges, bit residues and guards')

if __name__=='__main__':
    main(Path(sys.argv[1]))
