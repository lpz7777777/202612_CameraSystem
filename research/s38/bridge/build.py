#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compile the host JPEG oracle and two offline ARM images to a scratch path."""
from pathlib import Path
import sys,subprocess
from hashlib import sha256
from generate import here,root,s36,s35,generate
def build(work):
    assert __debug__
    def run(args,wd=work):
        return subprocess.run(args,cwd=wd,check=True,stdout=subprocess.PIPE,timeout=240).stdout
    generate(work)
    module=s36/'jstream.merged'
    assert sha256(module.read_bytes()).hexdigest()=='8253dcee6afb9f93c71b0d401612e85c383bc083a18011d9acca4f601696ea42'
    build=Path((Path.home()/'ml700d-work/s36.path').read_text().strip())/'platform/700D.115/build'
    objs=[build/(s+'.o') for s in ('lib_a-memcpy-stub','lib_a-memset','lib_a-memccpy','memcmp','strncpy')]
    (work/'trap.c').write_text('int raise(int n){__builtin_trap();}\n')
    cc=['arm-none-eabi-gcc','-mcpu=arm946e-s','-marm','-mfloat-abi=soft','-ffreestanding','-fno-stack-protector',
        '-fno-common','-fno-asynchronous-unwind-tables','-fno-unwind-tables','-fno-strict-aliasing','-fwrapv']
    run(cc+['-O2','-I',root/'firmware/s11/color','-I',root/'firmware/s12/color','-I',here,'-c','candidate.c','-o','color.o'])
    run(cc+['-O3','-c',s35/'fast.c',s35/'pack.c',here/'store.S','trap.c'])
    run(cc+['-O3','-c',here/'pack.S','-o','p38.o'])
    run(cc+['-O2','-Wall','-Wextra','-Werror','-c',here/'bands.c'])
    for name,objects in [('reference',[module,'fast.o','pack.o']),('direct',['color.o','store.o','p38.o','bands.o'])]:
        run(cc+['-nostdlib','-Wl,-Ttext=0x10000,-efilm_init','-o',name+'.elf',*objs,'trap.o',*objects,'-lgcc'])
    info=run(['arm-none-eabi-size','color.o',s36/'jstream.color','pack.o','store.o','fast.o','p38.o','bands.o'])
    print(info.decode(),flush=True)
    run(['gcc','-std=c11','-O3','-shared','-fPIC',here/'count.c','-o','counter.so'])
    # Reuse a verified private build if present. Otherwise build the same IJG
    # source in this run's temporary directory without touching S37 files.
    j=root/'private/organization/s37-tests/decode/jpeg-10'
    if not ((j/'.libs/libjpeg.a').is_file() and sha256((j/'.libs/libjpeg.a').read_bytes()).hexdigest()=='f7b049792053b29b482a9feaef13dbd7a3832b6e3cfe2e2c48fbb8606612eec9'):
        archive=root/'firmware/s11/jpeg/jpegsrc.v10.tar.gz'
        assert sha256(archive.read_bytes()).hexdigest()=='8b9eaa13242690ebd03e1728ab1edf97a81a78ed6e83624d493655f31ac95ab5'
        j=work/'jpeg-10'
        run(['tar','-xzf',archive,'--no-same-owner'])
        run(['bash','configure','--disable-shared','--enable-static'],j)
        run(['make','-j4','libjpeg.la'],j)
    sys.path.insert(0,str(root/'research/s34/encode'))
    from pictures import runs,prove,frame
    runs(work)
    prove.tables.generate(frame('post').core,work/'profile.h')
    for name,src in [('decode',[s35/'decode.c',s35/'fast.c']),('tiles',['tiles.c'])]:
        run(['gcc','-std=c11','-O2','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',
             '-I',j,'-I',work,'-I',prove.s30,*src,j/'.libs/libjpeg.a','-lm','-o',name])
if __name__=='__main__':build(Path(sys.argv[1]).resolve())
