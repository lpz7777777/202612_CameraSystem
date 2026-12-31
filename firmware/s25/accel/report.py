#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Aggregate paired, in-memory C200 ARM instruction counts, independent of wall time."""
from pathlib import Path
import sys, json, hashlib, re
d=Path(sys.argv[1])
root=Path(__file__).resolve().parents[3]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def stage(x, group):
    return sum(x["functions"].get(name,0) for name in group.split())
versions=("s24","s25")
groups=dict(idct="s14_idct4 s21_idct2 jpeg_idct_islow s25_idct",
            fdct="jpeg_fdct_islow s16_quant", upsample="h2v1_merged_upsample",
            entropy="s21_pack decode_mcu encode_mcu_huff jpeg_fill_bit_buffer jpeg_huff_decode")
mods={ver:sha(root/f"build/700D.115-{ver}/ML/FILM/JSTREAM.MO") for ver in versions}
manifest=(d/"modules.sha256").read_text().splitlines()
assert all(f"{digest}  build/700D.115-{ver}/ML/FILM/JSTREAM.MO" in manifest for ver,digest in mods.items())
photos={}
for n in range(3145,3150):
    row={}
    for v in versions:
        s=json.loads((d/f"{v}-{n}.json").read_text())
        expected=root/f'private/organization/s24-field/card/DCIM/100CANON/IMG_{n}.JPG'
        assert s['jpg_sha256']==sha(expected)
        log=(d/f"{v}-{n}.log").read_text()
        info=re.search(r'ARM main (\d+).*arena (\d+) / (\d+) color workspace (\d+) stack (\d+) matches_host True',log)
        assert info and int(info[1])==expected.stat().st_size
        row[v]={"instructions":s["total"], "functions":{k:stage(s,g) for k,g in groups.items()},
                "arena":int(info[2]),"color":int(info[4]),"stack":int(info[5])}
    row["jpeg_sha256"]=s["jpg_sha256"]
    row["reduction_percent"]=round(100*(1-row['s25']['instructions']/row['s24']['instructions']),4)
    photos[n]=row
sums={v:sum(row[v]['instructions'] for row in photos.values()) for v in versions}
reduction=round(100*(1-sums['s25']/sums['s24']),4)
summary=dict(modules=mods,totals=sums,reduction_percent=reduction,groups=groups,photos=photos)
print(json.dumps(summary,indent=2))
