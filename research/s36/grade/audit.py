#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Count executed data transfers in the pre-colour function for both ARM ELFs."""
from pathlib import Path
import subprocess
import json,re,sys
here=Path(__file__).resolve().parent
root=here.parents[2]
d=Path(sys.argv[1])
cache=json.loads((here/'cache.json').read_text())
base=json.loads((root/'firmware/s36/accel/frame3200.json').read_text())
ref={3200:base['s36']['total']}
for row in json.loads((root/'firmware/s36/accel/measurements.json').read_text())['photos']:
    ref[row['number']]=row['s36']['total']
def analyze(num,key):
    data=json.loads((d/f'{key}-{num}.json').read_text())
    stats={int(k,16):v for k,v in data.pop('slots').items()}
    proc=subprocess.check_output(['arm-none-eabi-objdump','-d',str(d/f'{key}.elf')],text=True)
    ins={int(x,16):(op,args) for x,op,args in re.findall(r'^\s*([a-f0-9]+):\s+[a-f0-9]{8}\s+(\w+)\s+([^\n]+)',proc,re.M)}
    hits=miss=read=write=loadb=storeb=0
    seen=set()
    for addr,count in stats.items():
        op,args=ins[addr]
        width=4
        if op=='ldmibeq':
            assert ins[addr+4][0]=='beq' and ins[addr+8][0]=='str'
            outside=stats.get(addr+8,0)
            count-=outside
            hits+=count
            miss+=outside
        if op in ('ldmibeq','stmib','push','pop'):
            count*=args.split('{')[1].split('}')[0].count(',')+1
        elif op in ('ldrb','strb'): width=1
        elif op=='ldrh': width=2
        elif op not in ('ldr','str'):
            assert not op.startswith(('ld','st')),op
            continue
        seen.add(op)
        if op in ('str','strb','push','stmib'): write+=count;storeb+=count*width
        else: read+=count;loadb+=count*width
    if key=='s28':
        if d.name=='dark': assert hits+miss==5184*3456-cache[str(num)]['active']
        else: assert hits+miss==5184*3456
        rate=round(100*hits/(hits+miss),5)
        if d.name!="dark": assert rate==cache[str(num)]['rgb']['8']['xor_pct'],(num,rate)
        data.update(hits=hits,misses=miss,hit_pct=rate)
    else: assert data['total']==ref[num]
    data.update(reads=read,writes=write,read_bytes=loadb,written_bytes=storeb,
                transfers=read+write,data_bytes=loadb+storeb)
    return data

report={}
for n in (3200,3163,3171):
    old,new=(analyze(n,k) for k in ('orig','s28'))
    assert old['jpeg_sha256']==new['jpeg_sha256']
    delta={k:round(100*(new[k]/old[k]-1),5) for k in
           ('total','rgb','reads','writes','transfers','data_bytes')}
    report[n]=dict(s36=old,prototype=new,change_pct=delta)
print(json.dumps(report,indent=2))