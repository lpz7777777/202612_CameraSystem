#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare both the pre-encoder RGB and whole archived JPEGs, no media I/O."""
from pathlib import Path
import ctypes as c
import hashlib
import json
import re
import sys

from elftools.elf.elffile import ELFFile
from unicorn import UC_HOOK_BLOCK
import unicorn.unicorn as un

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'private/organization'))
sys.path.insert(0,str(ROOT/'firmware/s11/jpeg/tests'))
import diagnose_s12_jpeg as tests
from arm import Arm
from pages import pages


class Capture(Arm):
    def call(self, name,*args):
        if name=='film_init':
            self.stride=args[-2]*3
            if self.split:
                args=(*args[:3],args[3]|0x80000000,*args[4:])
        rc=super().call(name,*args)
        if name=='film_row' and rc==1:
            self.rgb.extend(self.uc.mem_read(args[2],self.stride))
        return rc


def digest(x):
    return hashlib.sha256(x).hexdigest()


def run(folder,ver,source,stock,dest,kib,layers=None):
    path=folder/(ver+'.elf')
    target=tests.Target.__new__(tests.Target)
    target.size=kib*1024
    target.a=a=Capture(path)
    a.rgb=bytearray()
    a.uc.mem_map(target.WORK,0x200000)
    lib=c.CDLL(str(folder/'count.so'))
    hook=un.uc_hook_h()
    counts=(c.c_uint64*(0x80000//4))()
    assert un._uc.uc_hook_add(a.uc._uch,c.byref(hook),UC_HOOK_BLOCK,
                              lib.count,c.byref(counts),0x10000,0x7ffff)==0
    a.split=bool(layers)
    memory,guards=stock,[]
    if a.split:
        a.uc.mem_map(0x600000,0x100000)
        memory,guards=pages(a.uc,stock,layers,0x600000,seed=len(source))
    try:
        target.run(source,memory,dest)
    except RuntimeError as exc:
        if dest is not None or str(exc)!='ARM JPEG differs from host': raise
    if dest is None:
        dest=a.out.getvalue()
    assert a.out.getvalue()==dest
    tests.verify_metadata(source,dest)
    for addr,blob in guards:
        assert a.uc.mem_read(addr,len(blob))==blob
    assert len(a.rgb)==3*(tests.W*tests.H+tests.TW*tests.TH)
    functions={}
    with path.open('rb') as f:
        for sym in ELFFile(f).get_section_by_name('.symtab').iter_symbols():
            if sym['st_info']['type']!='STT_FUNC': continue
            i=sym['st_value']//4
            n=sum(counts[i:i+sym['st_size']//4])
            if n: functions[sym.name]=functions.get(sym.name,0)+n
    amount=sum(counts)
    print(ver,amount,'instructions, RGB',len(a.rgb),'JPEG',len(dest),flush=True)
    return a.rgb,dest,dict(layers=layers,total=amount,functions=functions,rgb_sha256=digest(a.rgb),
                      rgb_bytes=len(a.rgb),jpg_sha256=digest(dest),base_sha256=digest(source),
                      bin_sha256=digest(stock),film=tests.LUT_ID,arena_kib=kib)


def main(folder,number):
    assert 3158<=number<=3165
    card=ROOT/'private/organization/s26-field/card'
    film=card/'ML/FILM'
    name=f'IMG_{number}.JPG'
    dcim=(card/'DCIM/100CANON'/name).read_bytes()
    source=(film/'BACKUP/100CANON'/name).read_bytes() if number<=3162 else dcim
    dest=dcim if number<=3162 else None
    entry,=[s for s in (film/'S26.LOG').read_text().splitlines() if name in s and (' E00 ' if dest else ' E63 ') in s]
    fields=dict(re.findall(r'(\w+)=([^ ]+)',entry))
    tests.LUT_ID=int(fields['film'])
    assert tests.LUT_ID==1
    stock=(film/f'{tests.LUT_ID:02d}.BIN').read_bytes()
    assert tests.fnv(stock)==int(fields['recipe'],0)
    input_args=source,stock,dest,int(fields['kb'])
    ref,expected,first=run(folder,'ref',*input_args)
    layers=([11]*3,[6]*5+[3],[3]*11)[(number-3158)%3]
    new,result,second=run(folder,'new',source,stock,expected,int(fields['kb']),layers)
    assert ref==new and result==expected
    assert first['functions']['sf_color_arm']==second['functions']['sf27_color_arm']
    assert second['functions'].get('sf26_detail',0)>0
    for ver,stats in [('ref',first),('new',second)]:
        (folder/f'{ver}-{number}.json').write_text(json.dumps(stats,indent=2)+'\n')
    print('PASS',number,'RGB, thumbnail and JPEG byte-identical to', 'S26 DCIM' if dest else 'S26 replay')


if __name__=='__main__':
    main(Path(sys.argv[1]),int(sys.argv[2]))
