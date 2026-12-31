#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Apply the calibrated S21 coordinate tables to a generated .color.c only."""
from pathlib import Path
import json, sys

target=Path(sys.argv[1])
if not target.name.endswith('.color.c') or not target.is_file() or target.is_symlink():
    raise ValueError('expected a generated .color.c')
source=target.read_text()
if '#define SF21_FAST' not in source:
    raise ValueError('expected S21 scratch translation unit')
rows=json.loads(Path(__file__).with_name('measurements.json').read_text())
assert [r['id'] for r in rows]==list(range(1,11))
assert all(len(r['slope'])==99 and all(0<=i<=255 for i in r['slope']) for r in rows)
checks=','.join(str(r['checksum'])+'u' for r in rows)
tables=',\n'.join('        {'+','.join(map(str,r['slope']))+'}' for r in rows[:9])
anchor='    for (int i=0;i<256;++i) f->texture[i]=sf_grain[i]*b[20];'
assert source.count(anchor)==1
source=source.replace(anchor,'''    /* S21. Keep all original BIN nodes. Only the default, checksummed
     * packs use the calibrated intra-cell slope. The per-pixel code and
     * scratch layout stay identical, including the ARM fast paths. */
    static const uint32_t sf21_pack_ids[10]={'''+checks+'''};
    static const uint8_t sf21_q7[9][99]={
'''+tables+'''
    };
    if (id>=1 && id<=10 && f->checksum==sf21_pack_ids[id-1]) {
        if (id==10 && f->mono) {
            /* z=3R+6G+B. The existing lookup i=(z+5)>>1 groups two
             * consecutive densities centred at 2i-4.5. Evaluate the
             * diagonal at those centres, in units of 1/2550 of a node.
             * The final centre is 81584/2550 < 32. */
            uint16_t *map=(uint16_t *)f->coord;
            for (unsigned i=0;i<1278;i++) {
                unsigned pos=i<3?0:i*64-144;
                unsigned cell=pos/2550, t=pos-cell*2550;
                const uint16_t *p=f->lut+3369*cell;
                unsigned grey=(p[0]*(2550-t)+p[3369]*t+1275)/2550;
                map[i]=grey-(grey>>8);
            }
        } else if (id<10 && !f->mono) {
            for (unsigned c=0;c<3;c++)
                for (int i=0;i<256;i++) {
                    int q=(i+4)>>3;
                    int slope=sf21_q7[id-1][33*c+q];
                    int delta=((i*256-q*2040)*slope+64)>>7;
                    uint32_t *entry=f->coord+256*c+i;
                    *entry=(*entry&65535u)|((uint32_t)delta<<16);
                }
        }
    }
'''+anchor)
target.write_text(source)
