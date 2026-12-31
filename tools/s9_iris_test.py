"""Check S9's shipping ARM renderer with a memory-backed LCD, no SD I/O.

Call check(a, DISPLAY) after test_panels() loads dials.dat, as in arm_test.py.
SPDX-License-Identifier: GPL-2.0-or-later
"""
from hashlib import sha256
from s9_iris import STEPS, NOMINAL, ML_AV


def check(a, display):
    x,y,size = 74,61,260
    stride = 960
    guard = b'\xee'*(482*stride)
    a.uc.mem_write(display-stride, guard)
    for xx,yy in ((-1,0),(0,-1),(461,0),(0,221)):
        a.call('panel_iris_blit',35,xx,yy,limit=3_000_000)
        assert bytes(a.uc.mem_read(display-stride,len(guard))) == guard

    def render(av):
        a.uc.mem_write(display-stride, guard)
        a.call('panel_iris_blit',av,x,y,limit=3_000_000)
        screen = a.uc.mem_read(display-stride,len(guard))
        box=[]
        for j in range(size):
            pos=(y+1+j)*stride+x
            box.append(bytes(screen[pos:pos+size]))
            screen[pos:pos+size]=guard[:size]
        assert screen == guard, ('iris cell overflow',av)
        packed = b''.join(box)
        assert min(packed)>=1 and max(packed)<128, ('transparent/invalid palette',av)
        assert box[129][129]==2, ('expected a dark opening',av)
        return box

    # Inspect only visible blades, excluding both the number and arc.
    # Comparing the full cell could hide a frozen iris behind a moving label.
    signatures=set()
    pixels={}
    arcs={}
    for av in STEPS:
        frame=render(av)
        blade=b''.join(row[78:182] for row in frame[41:102]+frame[158:219])
        digest=sha256(blade).digest()
        assert digest not in signatures, ('duplicate blade geometry',av)
        signatures.add(digest)
        pixels[av]=blade
        arcs[av]=b''.join(frame).count(19)
        if av==28:
            neutral=frame
    assert render(0)==neutral
    for values in (sorted(set(ML_AV)),NOMINAL):
        for f,g in zip(values,values[1:]):
            assert arcs[f]<=arcs[g], ('reverse arc',f,g)
    kit=[v for v in NOMINAL if 35<=v<=360]
    differences=[sum(a!=b for a,b in zip(pixels[f],pixels[g])) for f,g in zip(kit,kit[1:])]
    assert min(differences)>=150, ('insufficient blade motion',min(differences))
    print(f'PASS iris: {len(signatures)} separate blade positions, '
          f'{len(kit)} nominal f/3.5-f/36 values, min {min(differences)} visible pixels changed, '
          'arc, missing lens and bounds')
