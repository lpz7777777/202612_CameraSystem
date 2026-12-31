#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare the S39 3245 camera buffers with independent host S35 / S36 / IJG."""
from pathlib import Path
import argparse, sys, hashlib, json, math, subprocess, os, tempfile

from band import ROOT, OUT, HERE, IJG, LIB, sha, analyze, build

S35 = ROOT/'research/s35/bridge'
CORE = ROOT/'private/organization/s36-tests/grade/jstream.color.c'
LUTS = [ROOT/f'build/700D.115-s38a/ML/FILM/{i:02d}.BIN' for i in range(1,11)]
FIRST = OUT.parent/'decode/first.uyvy'
NJOBS, W, N = 12, 5184, 82944
JOBS = list(range(1,11))+[8,8]


def require(test,message):
    if not test:
        raise ValueError(message)


def pixels(raw,ref):
    require(len(raw)==len(ref),'Decoded raster length differs')
    def stats(a,b):
        diff=[abs(x-y) for x,y in zip(a,b)]
        mse=sum(x*x for x in diff)/len(diff)
        return dict(n=len(a),different=sum(bool(x) for x in diff),mae=round(sum(diff)/len(a),6),
                    max=max(diff),psnr_db=round(10*math.log10(65025/mse),5) if mse else None)
    center=bytes(i^128 for i in range(256))
    a,b=raw[::2].translate(center),ref[::2].translate(center)
    return dict(y=stats(raw[1::2],ref[1::2]),cb=stats(a[::2],b[::2]),cr=stats(a[1::2],b[1::2]))


def compile_tools(work):
    build()
    assert sha(CORE)=='a56b1591fe4ce5890506819e33cef755112a204d1d0ebae7dab60755d4428ddb'
    flags=['gcc','-std=c11','-O2','-Wall','-Wextra','-Werror','-fwrapv','-fsanitize=undefined',
           '-fno-sanitize-recover=all']
    env=dict(os.environ,TMPDIR=str(work))
    subprocess.run([*flags,'-I',ROOT/'firmware/s11/color','-I',ROOT/'firmware/s12/color',
                    HERE/'reference.c',S35/'fast.c',S35/'pack.c',CORE,'-o',work/'ref'],
                   cwd=work,env=env,check=True)
    subprocess.run([*flags,'-I',IJG,HERE/'simulate.c',LIB,'-lm','-o',work/'simulate'],
                   cwd=work,env=env,check=True)


def references(work,src):
    raw=subprocess.check_output([work/'ref',src,*LUTS],cwd=work,timeout=30)
    require(len(raw)==10*N,'Expected exactly 8 rows from each of 10 LUTs')
    frames=[raw[(i-1)*N:i*N] for i in JOBS]
    return frames


def generate(work,folder):
    folder.mkdir(parents=True,exist_ok=True)
    require(not any(folder.iterdir()),'--generate requires a new or empty output directory')
    (folder/'decode.uyvy').write_bytes(FIRST.read_bytes())
    for i,p in enumerate(references(work,FIRST),1):
        src=folder/f'{i:02d}.uyvy'
        src.write_bytes(p)
        payload=subprocess.check_output([work/'simulate',src,str(max(0,i-10))],cwd=work)
        (folder/f'{i:02d}.jpg').write_bytes(payload)
    (folder/'host-only.txt').write_text('Synthetic host controls from IJG 10. Not camera data.\n')


def verify(work,folder):
    src=folder/'decode.uyvy'
    decoded=src.read_bytes()
    first=FIRST.read_bytes()
    require(len(decoded)==len(first)==W*2*56,'Expected a 5184x56 packed buffer')
    expected=references(work,src)
    host=(folder/'host-only.txt').is_file()
    report=dict(host_only=host,
                geometry=dict(source=[5184,56],filter=[5184,3456],input_rows=51,lookahead=43,output=[5184,8]),
                decode_sha256=sha(src),ijg_decode_sha256=sha(FIRST),decode_vs_ijg=pixels(decoded,first),
                implementation=dict(color=sha(CORE),unpack=sha(S35/'fast.c'),pack=sha(S35/'pack.c'),
                                    ijg=sha(LIB)),jobs=[])
    passed=True
    for i,film in enumerate(JOBS,1):
        p=folder/f'{i:02d}.uyvy'
        raw=p.read_bytes()
        require(len(raw)==N,f'{p.name} expected 82,944 bytes')
        wanted=expected[i-1]
        ok=raw==wanted
        sample=analyze(p,folder/f'{i:02d}.jpg')
        item=dict(job=i,film=film,lut_sha256=sha(LUTS[film-1]),match=ok,
                  expected_sha256=hashlib.sha256(wanted).hexdigest(),band=sample)
        if not ok:
            item.update(errors=pixels(raw,wanted),first_bad_offset=next(k for k in range(N) if raw[k]!=wanted[k]))
        if host and ok:
            assert sample['hw_vs_ijg_same_dqt']['all']['different']==0
            assert sample['dc_vs_ijg_same_dqt']['different']==sample['ac_vs_ijg_same_dqt']['different']==0
            assert sample['dqt_q95']==(i<=10)
        passed &= ok
        report['jobs'].append(item)
    jobs=report['jobs']
    report['summary']=dict(jobs=len(jobs),lut_matches=sum(t['match'] for t in jobs),
                unique_tables=len({t['band']['dqt_zigzag_sha256'] for t in jobs}),
                unique_dht=len({t['band']['dht_normalized_sha256'] for t in jobs}),
                matched_bytes=sum(t['match']*N for t in jobs),identical_08=len({jobs[j]['band']['uyvy_sha256'] for j in (7,10,11)})==1,
                standard_dht=sum(t['band']['dht_ijg'] for t in jobs),
                q95_tables=sum(t['band']['dqt_q95'] for t in jobs),
                unity_tables=sum(t['band']['dqt_ones'] for t in jobs),
                unique_luts=len({t['lut_sha256'] for t in jobs[:10]}),
                unique_outputs=len({t['band']['uyvy_sha256'] for t in jobs[:10]}))
    return report,passed


def main():
    assert __debug__
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',nargs='?',type=Path)
    ap.add_argument('--generate',action='store_true',help='Create decode.uyvy and 12 simulated controls in an empty folder')
    ap.add_argument('--json',type=Path,help='Save full details here instead of stdout')
    args=ap.parse_args()
    if args.folder is None and not args.generate:
        ap.error('Pass the capture directory, or --generate to self-test')
    require(sha(FIRST)=='8671c8e09f2ecc9c841251ccb2b29b4979c5bbaf33bc6b7680b3b2dfe7b9eb02','Unexpected 3245 reference')
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as t:
        work=Path(t)
        folder=args.folder.resolve() if args.folder else work/'sim'
        compile_tools(work)
        if args.generate:
            generate(work,folder)
        report,passed=verify(work,folder)
    details=json.dumps(report,indent=2)+'\n'
    if args.json:
        args.json.write_text(details,encoding='utf8')
    else:
        sys.stdout.write(details)
    print(('HOST MODEL' if report['host_only'] else 'CAPTURE'),json.dumps(report['summary']),file=sys.stderr)
    if not passed:
        sys.exit('UYVY mismatch, inspect the per-job error details')


if __name__=='__main__':
    main()
