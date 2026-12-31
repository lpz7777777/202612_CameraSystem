#!/usr/bin/env python3
"""Read-only verification of Studio S21 CR2s, including every RAW byte."""
from pathlib import Path
import struct
import hashlib
import argparse
from cr2_preview_probe import jpeg_frame, parse, require


def stream(jpg):
    require(jpeg_frame(jpg)[0] == (0xc0,5184,3456,8,(33,17,17)), "Bad frame")
    off = 2
    while off+4 <= len(jpg) and jpg[off] == 255 and 224 <= jpg[off+1] <= 239:
        off += 2 + int.from_bytes(jpg[off+2:off+4], "big")
    require(jpg[off:off+2] == b'\xff\xdb', 'Missing DQT')
    return jpg[:2]+jpg[off:]


def verify(original, jpg, result):
    old, field = parse(original)
    new, field2 = parse(result)
    pos, end = new[0]
    require(field == field2 == 122 and old[0][0] == pos <= 145620, "Unsafe IFD0 offset")
    require(original[1776:3312] == jpg[1678:3214] and
            original[924:944] == jpg[850:870] and original[684:687] == jpg[610:613],
            "Wrong JPEG and RAW pairing")
    require(new[1] == old[1] and new[2][0] == ((end+3)&~3) and
            new[2][1] == new[3][0] and new[3][1] == len(result) and
            old[3][1] == len(original), 'Unknown file layout')
    for i,j in [(0,122),(126,71682),(71686,71818),(71822,pos)]:
        require(original[i:j] == result[i:j], 'Unexpected metadata or thumbnail change')
    require(stream(jpg) == result[pos:end], 'Wrong main preview')
    require(not any(result[end:new[2][0]]), 'Nonzero padding')
    for i in (2,3):
        require(original[slice(*old[i])] == result[slice(*new[i])], 'RGB or sensor data changed')
    return pos, end-pos, hashlib.sha256(result[slice(*new[3])]).hexdigest()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path)
    parser.add_argument('--original', type=Path)
    parser.add_argument('--jpeg', type=Path)
    args = parser.parse_args()
    dst = args.target.absolute()
    src = args.original or dst.parents[2]/'ML/FILM/BACKUP'/dst.parent.name/dst.name
    jpg = args.jpeg or dst.with_suffix('.JPG')
    print('PASS',dst.name,*verify(src.read_bytes(),jpg.read_bytes(),dst.read_bytes()))
