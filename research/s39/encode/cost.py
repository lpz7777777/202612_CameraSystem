#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run identical coefficient stream in ARM and host. Instruction slots are not elapsed time."""
from io import BytesIO
import ctypes as ct
import json,sys,subprocess,os
from hashlib import sha256
from compare import ROOT,OUT,HERE,IJG,LIB,S30,build
sys.path.insert(0,str(ROOT/'firmware/s11/jpeg/tests'))
from arm import Arm,ARENA,WRITE,STACK
import unicorn.unicorn as un
from unicorn import UC_HOOK_BLOCK


def make():
    build()
    def compile(*args):
        subprocess.run(args,cwd=OUT,check=True,env=dict(os.environ,TMPDIR=str(OUT)))
    compile('gcc','-O3','-Wall','-Werror','-I',OUT,'-I',S30,'-I',IJG,
            HERE/'feed.c',LIB,'-lm','-o','feed')
    compile('gcc','-O3','-shared','-fPIC',ROOT/'research/s38/bridge/count.c','-o','counter.so')
    compile('arm-none-eabi-gcc','-nostdlib','-mcpu=arm946e-s','-marm',
            '-Wl,-Ttext=0x10000,-ebegin39','requant.o','-o','requant.elf')


def measure(n,ones):
    vm=Arm(OUT/'requant.elf')
    lib=ct.CDLL(str(OUT/'counter.so'))
    stats=(ct.c_uint64*10)()
    hook=un.uc_hook_h()
    assert not un._uc.uc_hook_add(vm.uc._uch,ct.byref(hook),UC_HOOK_BLOCK,lib.count,
                                  ct.byref(stats),0x10000,0x7ffff)
    source=BytesIO(subprocess.check_output([OUT/'feed',OUT/f'{n}.uyvy',str(ones)],timeout=60))
    vm.out,vm.short=BytesIO(),0
    mark=b'\xca'*64
    size=vm.call('st_size')+8
    vm.uc.mem_write(ARENA+size,mark)
    assert vm.call('begin39',ARENA,5184,WRITE,0)==1
    scan=ARENA+4096
    offsets=[]
    for i in range(432):
        nbytes=int.from_bytes(source.read(4),'little')
        assert 0<nbytes<524288
        vm.uc.mem_write(scan,source.read(nbytes))
        vm.uc.mem_write(scan+nbytes,mark)
        before=stats[0]
        assert vm.call('piece39',ARENA,i,scan,nbytes,ones)==1
        offsets.append(stats[0]-before)
        assert vm.uc.mem_read(ARENA+size,64)==mark and vm.uc.mem_read(scan+nbytes,64)==mark
    assert vm.call('end39',ARENA)==1
    expected=source.read()
    assert vm.out.getvalue()==expected
    stack=bytes(vm.uc.mem_read(STACK-16384,16384))
    return dict(frame=n,unity=ones,arm_slots=stats[0],peak_piece=max(offsets),
                state=size,stack=len(stack.lstrip(b'\xa7')),sha256=sha256(expected).hexdigest())


if __name__=='__main__':
    make()
    out=[]
    for n in (3243,3163):
        for one in (0,1):
            out.append(measure(n,one))
            print(out[-1],flush=True)
            (OUT/'cost.json').write_text(json.dumps(out,indent=2)+'\n')
