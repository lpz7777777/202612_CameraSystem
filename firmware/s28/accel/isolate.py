#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Joined report: S27 release + S27 color paired with S28 JPEG only."""
from pathlib import Path
import sys,json,hashlib
root=Path(__file__).resolve().parents[3]
old,new=map(Path,sys.argv[1:])
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert digest(new/'s27.elf')==digest(old/'s27.elf')
parts=dict(whole='',jpeg_and_glue='',color='',
           inverse='jpeg_idct_islow s27_idct s28_idct s21_idct2',
           mcu='decompress_onepass s28_zero4',entropy='s21_pack decode_mcu encode_mcu_huff jpeg_fill_bit_buffer jpeg_huff_decode',
           forward='s27_fused s28_fused',rgb_conversion='s27_unpack s28_unpack s14_422 h2v1_merged_upsample')
summary={k:[0,0] for k in parts}
rows=[]
for n in range(3163,3172):
    shot={'frame':n}
    expected=root/f'private/organization/s27-field/card/DCIM/100CANON/IMG_{n}.JPG'
    shot['jpg_sha256']=digest(expected)
    for idx,(d,version) in enumerate([(old,'s27'),(new,'s28')]):
        data=json.loads((d/f'{version}-{n}.json').read_text())
        assert data['jpg_sha256']==shot['jpg_sha256']
        log=(d/f'{version}-{n}.log').read_text()
        assert f'ARM main {expected.stat().st_size} CRC32' in log and 'matches_host True' in log
        f=data['functions']
        grp={k:sum(f.get(fn,0) for fn in funcs.split()) for k,funcs in parts.items()}
        color=sum(v for k,v in f.items() if k.startswith(('sf','film_')))
        grp.update(whole=data['total'],jpeg_and_glue=data['total']-color,color=color)
        if not idx:
            first=grp
            shot['s27']=data['total']
        else:
            assert grp['whole']<first['whole']
            assert all(grp[k]==first[k] for k in ('forward','rgb_conversion','color'))
            shot['s28_jpeg_s27_color']=data['total']
        for k,v in grp.items(): summary[k][idx]+=v
    rows.append(shot)
totals={key:{'s27':a,'s28_jpeg_s27_color':b,'reduction_percent':round(100*(1-b/a),4)}
        for key,(a,b) in summary.items()}
print(json.dumps({'s27_module':digest(root/'build/700D.115-s27/ML/FILM/JSTREAM.MO'),
                  's28_jpeg_s27_color_object':digest(new/'s21.o'),
                  'totals':totals,'groups':parts,'rows':rows},indent=2))

