#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay real Studio 700D source JPEGs with the unmodified S36 ARM package."""
from concurrent.futures import ProcessPoolExecutor
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
SAMPLES=ROOT/'private/studio-link/samples'
BASE=ROOT/'build/700D.115-s36/ML/FILM'
HASHES={'08.BIN':'d4763f401c109b12c84dfca0b366b03a11413f2d742db30f08a0979bc6652aba',
        'JSTREAM.MO':'8253dcee6afb9f93c71b0d401612e85c383bc083a18011d9acca4f601696ea42'}
SHOTS={3237:('s37','S37','20261223-005546-423184'),
       3239:('s37','S37','20261223-005859-652135'),
       3241:('s37a','S37.1',None),3243:('s37a','S37.1',None)}
def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def digest(data):return sha256(data).hexdigest()
def link(tmp):
    module=BASE/'JSTREAM.MO'
    assert digest(module.read_bytes())==HASHES[module.name]
    src=Path((Path.home()/'ml700d-work/s36.path').read_text().strip())
    objs=src/'platform/700D.115/build'
    bridge=[objs/(s+'.o') for s in ('lib_a-memcpy-stub','lib_a-memset','lib_a-memccpy','memcmp','strncpy')]
    trap=tmp/'trap.c'
    trap.write_text('int raise(int n) {__builtin_trap();}\n')
    elf=tmp/'s36.elf'
    subprocess.run(['arm-none-eabi-gcc','-march=armv5te','-marm','-mfloat-abi=soft','-Os','-ffreestanding',
                    '-fno-builtin','-nostdlib','-Wl,-Ttext=0x10000,-ejs_open','-o',elf,*bridge,trap,module,'-lgcc'],
                   check=True,cwd=tmp)
    return elf

def run(args):
    n,elf=args
    sys.path[:0]=[str(ROOT/p) for p in ('private/organization','firmware/s11/jpeg/tests','firmware/s28/accel')]
    import diagnose_s12_jpeg as tests
    from arm import Arm
    case,build,known=SHOTS[n]
    name=f'IMG_{n:04d}.JPG'
    folders=[f.parent for f in SAMPLES.glob('*/source.JPG') if (f.parent/'task.json').is_file() and
             load(f.parent/'task.json')['task']['photo']==name]
    if len(folders)!=1:raise RuntimeError(f'{name} expected one original, got {len(folders)}')
    folder,=folders
    assert known is None or folder.name==known
    before=load(folder/'before.json')
    job=load(folder/'task.json')['task']
    meta=load(folder/'jpeg.json')
    assert (before['build'],before['file'])==(build,n-1)
    assert (job['code'],job['state'],job['pct'],job['film'],job['raw'],job['recipe'])==('E00',3,100,8,1,2716427182)
    assert job['kb']==256
    for key,expected in HASHES.items():
        assert digest((BASE/key).read_bytes())==expected
        assert digest((ROOT/f'build/700D.115-{case}/ML/FILM'/key).read_bytes())==expected
    src=(folder/'source.JPG').read_bytes()
    expected=(ROOT/f'private/organization/{case}-tests/post{n}'/name).read_bytes()
    assert len(src)==job['rd'] and len(expected)==job['wr']==meta['size']
    assert meta['file']==name and meta['sha256']==digest(expected) and src!=expected
    assert meta['dimensions']==[5184,3456]
    stock=(BASE/'08.BIN').read_bytes()
    tests.LUT_ID=8
    target=tests.Target.__new__(tests.Target)
    target.size=256*1024
    layout,parts=job['jp30']['layout'],job['alloc']['lut_parts']
    if (layout,parts)==(1,1):
        arm=target.a=Arm(elf)
        arm.uc.mem_map(target.WORK,0x200000)
        payload=stock
        guards=[]
    elif (layout,parts)==(2,3):
        from segments import Camera,pages,UC_PROT_NONE
        arm=target.a=Camera(elf,n)
        arm.uc.mem_map(target.WORK,0x200000)
        arm.uc.mem_map(0x600000,0x100000)
        payload,guards=pages(arm.uc,stock,[11]*3,0x600000,seed=n)
        arm.uc.mem_protect(target.BIN+4096,0x35000,UC_PROT_NONE)
    else:
        raise ValueError(f'Unexpected layout {layout}/{parts}')
    with redirect_stdout(StringIO()) as log:target.run(src,payload,expected)
    if guards:arm.finish_checks()
    assert arm.uc.mem_read(target.BIN,len(payload))==payload
    assert all(arm.uc.mem_read(addr,len(page))==page for addr,page in guards)
    out=arm.out.getvalue()
    assert out==expected
    thumb=tests.verify_metadata(src,out)
    return dict(photo=name,version=build,sample=folder.name,film=8,recipe=job['recipe'],jpeg_layout=layout,
        lut_parts=parts,source_size=len(src),source_sha256=digest(src),camera_size=len(expected),arm_size=len(out),
        camera_sha256=digest(expected),arm_sha256=digest(out),thumbnail_bytes=thumb,
        complete_jpeg_identical=True,metadata_preserved=True,module_sha256=HASHES['JSTREAM.MO'],
        lut_sha256=HASHES['08.BIN'],trace=log.getvalue().splitlines())

def main():
    if not __debug__:raise RuntimeError('Assertions required')
    shots=[int(s) for s in sys.argv[1:]] or list(SHOTS)
    if any(n not in SHOTS for n in shots) or len(set(shots))!=len(shots):raise ValueError(shots)
    with TemporaryDirectory(prefix='s37-real-jpeg-') as d:
        elf=link(Path(d))
        with ProcessPoolExecutor(max_workers=min(len(shots),4)) as pool:
            for n,row in zip(shots,pool.map(run,[(n,elf) for n in shots])):
                (HERE/f'replay-{n}.json').write_text(json.dumps(row,indent=2)+'\n')
                print('PASS',n,row['arm_size'],row['arm_sha256'],flush=True)
if __name__=='__main__':main()
