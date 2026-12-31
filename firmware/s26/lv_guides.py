#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate small 8-bit RLE guides for the existing 700D ML Cropmarks renderer.

The renderer consumes palette indices, not the RGB approximation used by
desktop BMP viewers. Index 0 leaves the scene untouched. Rows contain only
1..255-pixel runs and explicit end markers, no delta/absolute shortcuts.
Use Z-prefixed names after the five original guides. Native ML accepts nine.
"""
from itertools import groupby
from pathlib import Path
import struct
import sys

W,H=720,480
LIGHT,SHADOW,TICK=69,46,15

def render(kind):
    pixels=[bytearray(W) for _ in range(H)]
    def fill(x,y,w,h,c):
        assert 0<=x<x+w<=W and 0<=y<y+h<=H
        for line in pixels[y:y+h]:
            line[x:x+w]=bytes([c])*w
    def frame(x,y,w,h):
        for j in (y,y+h-1):
            fill(x,j,w,1,LIGHT)
            for i in (x,x+w-20):
                fill(i,j,20,1,TICK)
        for i in (x,x+w-1):
            fill(i,y,1,h,LIGHT)
            for j in (y,y+h-20):
                fill(i,j,1,20,TICK)
    if kind=='ZTHIRDS':
        for i in (1,2):
            fill(240*i,0,1,H,LIGHT)
            fill(0,160*i,W,1,LIGHT)
        for x in (240,480):
            for y in (160,320):
                fill(x-5,y,11,1,TICK)
                fill(x,y-5,1,11,TICK)
    elif kind=='ZSAFE':
        frame(36,24,648,432)    # 90% action safe
        frame(72,48,576,384)    # 80% title safe
        for x in (72,647):
            for y in range(72,408,12):
                fill(x,y,1,10,0)
        for y in (48,431):
            for x in range(96,624,12):
                fill(x,y,10,1,0)
    elif kind=='ZPORTRT':
        frame(168,0,384,480)    # centered portrait 4:5
    elif kind=='ZSCOPE':
        for y in (0,391):
            fill(0,y,W,89,3)    # 720 x 302, approximately 2.39:1
        for y in (89,390):
            fill(0,y,W,1,SHADOW)
            for x in (0,700):
                fill(x,y,20,1,TICK)
    else:
        raise ValueError(kind)
    assert pixels[240][360]==0
    return pixels

def encode(rows):
    runs=bytearray()
    for row in reversed(rows):
        for c,group in groupby(row):
            n=len(list(group))
            while n>0:
                take=min(n,255)
                runs.extend((take,c))
                n-=take
        runs.extend((0,0))
    runs.extend((0,1))
    table=bytearray(256*4)
    for i in range(38,80):
        gray=(i-38)*255//41
        table[4*i:4*i+3]=bytes([gray])*3
    table[4*TICK:4*TICK+3]=bytes((0,182,213))
    table[12:15]=bytes((10,10,10))
    table[:3]=bytes((116,116,116))
    start=54+len(table)
    header=struct.pack('<2sIII IiiHHIIiiII', b'BM',start+len(runs),0,start,40,W,H,
                       1,8,1,len(runs),0,0,256,0)
    return header+table+runs

def verify(data,rows):
    assert len(data)<10000 and data[:2]==b'BM' and len(data)==struct.unpack_from('<I',data,2)[0]
    pos=struct.unpack_from('<I',data,10)[0]
    for row in reversed(rows):
        decoded=bytearray()
        while True:
            n,c=data[pos:pos+2]
            pos+=2
            if not n:
                assert c==0
                break
            decoded.extend(bytes([c])*n)
        assert len(decoded)==W and decoded==row
    assert data[pos:]==b'\x00\x01'

def generate(folder):
    folder.mkdir(parents=True,exist_ok=True)
    names=('ZTHIRDS','ZSAFE','ZSCOPE','ZPORTRT')
    files={p.name.upper() for p in folder.iterdir() if p.suffix.lower()=='.bmp'}
    if len(files|{name+'.BMP' for name in names})>9:
        raise ValueError("More than 9 cropmarks for 700D")
    for name in names:
        pixels=render(name)
        data=encode(pixels)
        verify(data,pixels)
        (folder/(name+'.BMP')).write_bytes(data)
        print(name,len(data))

if __name__=='__main__':
    generate(Path(sys.argv[1]))
