#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline whole-frame reference. Run from WSL in the existing project environment."""
import json,os,subprocess,hashlib,sys
from concurrent.futures import ThreadPoolExecutor
from results import ROOT,OUT,HERE,S35,CORE,LUTS,FIRST
from band import IJG,LIB,sha

KEYS={3245:('20261226-161324-423801','73e74f59c5ff4dbf3a825363b84e79bc02dac0702a6acea65db85bb115fc4c70'),
      3247:('20261226-163228-752584','24072ec7a31b0de81c77086cfc1e64b1f4247a34ab7f48b943c278f0e0622c25')}
GROUP=[(3245,i) for i in range(1,11)]+[(3247,8)]
W,H=5184,3456


def digest(b):
    return hashlib.sha256(b).hexdigest()


def scan(data):
    assert data[:2]==b'\xff\xd8' and data[-2:]==b'\xff\xd9'
    i=2
    while True:
        assert data[i]==255
        n=int.from_bytes(data[i+2:i+4],'big')
        assert n>=2 and i+2+n<len(data)-2
        if data[i+1]==218:
            return data[i+2+n:-2]
        i+=n+2


def execute(*args):
    subprocess.run(args,cwd=OUT,check=True,env=dict(os.environ,TMPDIR=str(OUT)),timeout=90)


def prepare():
    flags=['gcc','-O3','-std=c11','-Wall','-Wextra','-Werror','-fwrapv','-I',IJG]
    execute(*flags,'-I',ROOT/'firmware/s11/color','-I',ROOT/'firmware/s12/color',
            HERE/'frame.c',S35/'fast.c',S35/'pack.c',CORE,LIB,'-o',OUT/'frame')
    execute(*flags,S35/'decode.c',S35/'fast.c',LIB,'-o',OUT/'decode')
    for n,(key,expected) in KEYS.items():
        src=ROOT/f'private/studio-link/samples/{key}/source.JPG'
        assert sha(src)==expected
        execute(OUT/'decode',src,'/dev/null',OUT/f'{n}-native.raw')


def check(pair,replay):
    n,i=pair
    base=OUT/f'{n}-native.raw'
    variants=[]
    for step in (56,8):
        pix=OUT/f'{n}-{i}-{step}.px'
        jpg=OUT/f'{n}-{i}-{step}.enc'
        if replay:
            execute(OUT/'frame',base,LUTS[i-1],str(i),str(step),pix,jpg)
        assert pix.stat().st_size==2*W*H
        body=scan(jpg.read_bytes())
        with pix.open('rb') as f:
            head=f.read(W*16)
        variants.append((sha(pix),sha(jpg),body,head))
    assert variants[0]==variants[1]
    packed,jpeg,body,head=variants[0]
    rec=dict(frame=n,film=i,lut=sha(LUTS[i-1]),signed_uyvy=packed,first_8=digest(head),
             q95_jpeg=jpeg,q95_scan=digest(body),scan_size=len(body),identical_56_vs_8=True)
    if n==3245:
        host=json.loads((OUT/'cross.json').read_text())['arm_runs']
        expected=[v['sha256'] for v in host if v['film']==i]
        assert expected==[digest(head)]*2
        rec['matches_both_arm_first_8']=True
    if i==8:
        actual=OUT.parent/f'post{n}/IMG_{n}.JPG'
        assert body==scan(actual.read_bytes())
        rec.update(actual_sha256=sha(actual),sensor_file_scan_equal=True)
    print(n,i,len(body),'OK',flush=True)
    return rec


def main():
    assert __debug__ and sha(CORE)=='a56b1591fe4ce5890506819e33cef755112a204d1d0ebae7dab60755d4428ddb'
    assert sha(LIB)=='f7b049792053b29b482a9feaef13dbd7a3832b6e3cfe2e2c48fbb8606612eec9'
    replay='--existing' not in sys.argv
    if replay:
        prepare()
    inputs={}
    for n,(key,expected) in KEYS.items():
        assert sha(ROOT/f'private/studio-link/samples/{key}/source.JPG')==expected
        p=OUT/f'{n}-native.raw'
        assert p.stat().st_size==2*W*H
        with p.open('rb') as f:
            window=f.read(W*2*56)
        if n==3245:
            assert window==FIRST.read_bytes()
        inputs[n]=dict(source=expected,packed_sha256=sha(p),first_56=digest(window))
    with ThreadPoolExecutor(max_workers=3) as pool:
        out=list(pool.map(lambda arg:check(arg,replay),GROUP))
    report=dict(samples=inputs,rows=3456,delay=43,drain=43,groups56=61,final_rows56=40,
                groups8=432,complete_runs=22,generated_frames=out,hardware_full_frame=False)
    (OUT/'continuous.json').write_text(json.dumps(report,indent=2)+'\n')
    if '--keep' not in sys.argv:
        for n,i in GROUP:
            for step in (8,56):
                for suffix in ('px','enc'):
                    (OUT/f'{n}-{i}-{step}.{suffix}').unlink()
        for n in KEYS:
            (OUT/f'{n}-native.raw').unlink()


if __name__=='__main__':
    main()
