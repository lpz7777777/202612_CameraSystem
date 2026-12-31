#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Aggregate paired, in-memory Gold 200 ARM instruction counts, independent of wall time."""
from pathlib import Path
import sys, json, hashlib, re
d=Path(sys.argv[1])
root=Path(__file__).resolve().parents[3]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def stage(x, group):
    return sum(x["functions"].get(name,0) for name in group.split())
versions=("s26","s27")
groups=dict(idct="s14_idct4 s21_idct2 jpeg_idct_islow s26_idct s27_idct",
            fdct="jpeg_fdct_islow s16_quant s26_fused s27_fused", convert="s14_422 h2v1_merged_upsample s26_unpack s27_unpack",
            entropy="s21_pack decode_mcu encode_mcu_huff jpeg_fill_bit_buffer jpeg_huff_decode")
mods={ver:sha(root/f"build/700D.115-{ver}/ML/FILM/JSTREAM.MO") for ver in versions}
manifest=(d/"modules.sha256").read_text().splitlines()
assert all(f"{digest}  build/700D.115-{ver}/ML/FILM/JSTREAM.MO" in manifest for ver,digest in mods.items())
photos={}
for n in range(3158,3166):
    look=1
    row={"film":look,"reference":"camera" if n<=3162 else "S26 offline"}
    recipe=Path('ML/FILM')/f'{look:02d}.BIN'
    assert all((root/'build'/('700D.115-'+v)/recipe).read_bytes()==
               (root/'private/organization/s26-field/card'/recipe).read_bytes() for v in versions)
    for v in versions:
        s=json.loads((d/f"{v}-{n}.json").read_text())
        expected=root/f'private/organization/s26-field/card/DCIM/100CANON/IMG_{n}.JPG'
        if n>=3163: expected=root/f"private/organization/s26-field/offline/IMG_{n}.JPG"
        assert s['jpg_sha256']==sha(expected)
        log=(d/f"{v}-{n}.log").read_text()
        info=re.search(r'ARM main (\d+).*arena (\d+) / (\d+) color workspace (\d+) stack (\d+) matches_host True',log)
        assert info and int(info[1])==expected.stat().st_size
        color=sum(value for k,value in s["functions"].items() if k.startswith(("sf","film_")))
        row[v]={"instructions":s["total"],"color_slots":color,"noncolor_slots":s["total"]-color,
                "functions":{k:stage(s,g) for k,g in groups.items()},
                "arena":int(info[2]),"color":int(info[4]),"stack":int(info[5])}
    assert row['s27']['arena']==row['s26']['arena'], (n,row)
    assert row['s27']['arena']<=256*1024
    assert row['s27']['stack']<16384
    assert row['s26']['instructions']>row['s27']['instructions']
    row["jpeg_sha256"]=s["jpg_sha256"]
    row["reduction_percent"]=round(100*(1-row['s27']['instructions']/row['s26']['instructions']),4)
    photos[n]=row
sums={v:sum(row[v]['instructions'] for row in photos.values()) for v in versions}
reduction=round(100*(1-sums['s27']/sums['s26']),4)
parts={}
for k in ("color_slots","noncolor_slots",*groups):
    totals={v:sum(row[v]["functions"][k] if k in groups else row[v][k]
                  for row in photos.values()) for v in versions}
    totals["reduction_percent"]=round(100*(1-totals["s27"]/totals["s26"]),4)
    parts[k]=totals
summary=dict(modules=mods,totals=sums,reduction_percent=reduction,
             groups=groups,parts=parts,photos=photos)
print(json.dumps(summary,indent=2))
