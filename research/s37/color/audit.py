#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import subprocess,json,re,sys
tmp=Path(sys.argv[1])
base=json.loads(Path('research/s36/grade/audit.json').read_text())
results={}
for variant in ('adjacent','vertex'):
    d=tmp/variant
    listing=subprocess.check_output(['arm-none-eabi-objdump','-d',str(d/'s28.elf')],text=True)
    ops={int(addr,16):(op,args) for addr,op,args in re.findall(r'^\s*([a-f0-9]+):\s+[a-f0-9]{8}\s+(\w+)\s+([^\n]+)',listing,re.M)}
    for num in ('3200','3163','3171'):
        row=json.loads((d/('s28-'+num+'.json')).read_text())
        ref=base[num]['s36']
        assert row['jpeg_sha256']==ref['jpeg_sha256']
        slots={int(a,16):b for a,b in row.pop('slots').items()}
        read=write=loads=stores=tests=hits=0
        for a,b in slots.items():
            op,args=ops[a]
            if op==('beq' if variant=='adjacent' else 'bne') and ops[a-4][0]=='cmp' and ('lr, ip' in ops[a-4][1] if variant=='adjacent' else 'lr, #0' in ops[a-4][1]):
                tests+=b
                hits+=b-slots.get(a+4,0) if variant=='adjacent' else slots.get(a+4,0)
            width=4
            if op in ('push','pop'):b*=args.split('{')[1].split('}')[0].count(',')+1
            elif op in ('ldrb','strb'):width=1
            elif op=='ldrh':width=2
            elif op not in ('ldr','str'):
                assert not op.startswith(('ld','st')),op
                continue
            if op in ('str','strb','push'): write+=b;stores+=width*b
            else:read+=b;loads+=width*b
        row.update(reads=read,writes=write,transfers=read+write,data_bytes=loads+stores,
                   read_bytes=loads,written_bytes=stores,tests=tests,fast=hits,hit_pct=round(100*hits/tests,4))
        delta={k:round(100*(row[k]/ref[k]-1),5) for k in ('total','rgb','reads','writes','transfers','data_bytes')}
        row['version']=variant
        results.setdefault(num,{'baseline':ref})[variant]=dict(measurements=row,change_pct=delta)
print(json.dumps(results,indent=2))
