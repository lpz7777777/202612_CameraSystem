#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""ARM instruction slot cost and exact equivalence to S32's verified split."""
from bands import *
import sys
from io import BytesIO
import ctypes as C
sys.path.insert(0,str(ROOT/'firmware/s11/jpeg/tests'))
from arm import Arm,WRITE
import unicorn.unicorn as un
from unicorn import UC_HOOK_BLOCK

def make_tables(ht,n=10):
    lines=['#define NLOOK '+str(n)]
    for name,idx in [('f_ay',16),('f_ac',17)]:
        record=ht[idx]
        table={};code=0;j=17
        for size,count in enumerate(record[1:17],1):
            for _ in range(count):
                table[size,code]=record[j]
                j+=1;code+=1
            code<<=1
        entries=[]
        for look in range(1<<n):
            total=k=eob=0
            while total<n:
                for length in range(1,n-total+1):
                    code=(look>>(n-total-length))&((1<<length)-1)
                    if (length,code) in table:break
                else:break
                token=table[length,code]
                needed=length+(token&15)
                if total+needed>n:break
                total+=needed
                if token==0:
                    eob=4096;break
                k+=1+(token>>4)
                if k>=63:break
            entries.append(total|(k<<5)|eob)
        lines.append('static const unsigned short '+name+'[]={'+','.join(map(str,entries))+'};')
    (OUT/'fast_tables.h').write_text('\n'.join(lines)+'\n')

def build(ht,n=10):
    make_tables(ht,n)
    run('arm-none-eabi-gcc','-O3','-mcpu=arm946e-s','-marm','-mfloat-abi=soft',
        '-ffreestanding','-nostdlib','-I',prove.s30,'-I',OUT,'-Wl,-Ttext=0x10000,-ebegin39',
        '-o',OUT/'fast.elf',HERE/'fast.c')
    run('gcc','-O3','-shared','-fPIC','-x','c','-','-o',OUT/'count.so',
        src=b'#include <stdint.h>\nvoid count(void *u,uint64_t a,uint32_t n,uint64_t *v){*v+=n/4;}')

def measure(path,ht,rows=56):
    core,h,b,sof=prove.parse(path)
    assert h==ht
    head=len(core)+2
    want=[tile[head:-2] for tile in pieces(b,head,sof,rows)]
    lib=C.CDLL(str(OUT/'count.so'))
    buf=(C.c_uint64*1)()
    arm=Arm(OUT/'fast.elf')
    hook=un.uc_hook_h()
    assert un._uc.uc_hook_add(arm.uc._uch,C.byref(hook),UC_HOOK_BLOCK,lib.count,C.byref(buf),0x10000,0x7ffff)==0
    arm.short=0
    scan=b[head:-2]
    arm.uc.mem_map(0x400000,0x1000000)
    arm.uc.mem_write(0x400000,scan)
    result={}
    for fast in [1,0]:
        start=buf[0]
        assert arm.call('begin39',0x400000,len(scan),WRITE)==1
        for i,tile in enumerate(want):
            arm.out=BytesIO()
            assert arm.call('band39',min(rows,3456-i*rows),fast)==1,(fast,i)
            assert arm.out.getvalue()==tile,(fast,i,len(tile),len(arm.out.getvalue()))
        assert arm.call('end39')==1
        result['fast' if fast else 'base']=buf[0]-start
        print(path.parent.name,fast,result,flush=True)
    result['percent_saved']=round(100*(1-result['fast']/result['base']),3)
    return dict(name=path.parent.name,rows=rows,**result)
if __name__=='__main__':
    _,ht,_,_=prove.parse(prove.sample)
    build(ht)
    path=ROOT/'private/studio-link/samples/20261226-161324-423801/source.JPG'
    result=measure(path,ht)
    (OUT/'cost.json').write_text(json.dumps(result,indent=2)+'\n')
