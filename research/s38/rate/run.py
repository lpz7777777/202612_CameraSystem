#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import json,sys,subprocess,tempfile,concurrent.futures,os,time
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'bridge'))
from exercise import Branch,read,digest,W,H,root
from build import build
out=root/'private/organization/s38a-tests/rate'
chart=out.parent/'chart/261226-160445/output.jpg'
frames=[3243,3163,3237,3239,3241,3171]
def case(work,n):
    old=read(root/f'private/organization/s38-tests/bridge/{n}.json')
    if n in (3163,3171):
        src=root/f'private/organization/s27-field/card/ML/FILM/BACKUP/100CANON/IMG_{n}.JPG'
        label='s37a'
    else:
        rec=read(root/f'research/s37/color/replay-{n}.json')
        src=root/'private/studio-link/samples'/rec['sample']/'source.JPG'
        label='s37a' if rec['version']=='S37.1' else 's37'
    assert digest(src)==old['source']
    film=old['film']
    lut=(root/f'build/700D.115-{label}/ML/FILM/{film:02d}.BIN').read_bytes()
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        tmp=Path(tmp)
        raw,graded=tmp/'in.uyvy',tmp/'graded.uyvy'
        subprocess.run([work/'decode',src,'/dev/null',raw],check=True,cwd=tmp)
        direct=Branch(work,'direct')
        direct.start(lut,old['lut_parts'],n,film)
        with raw.open('rb') as f,graded.open('wb') as g:
            for y in range(H+old['lookahead']):
                row=f.read(2*W) if y<H else b''
                g.write(direct.next(row))
        direct.check(True)
        assert graded.stat().st_size==2*W*H and digest(graded)==old['graded_uyvy']
        result=subprocess.check_output([work/'rate',graded,chart],cwd=tmp)
        a,b=map(int,result.split())
        assert a==old['entropy_matched']
        r=dict(frame=n,source=old['source'],graded_uyvy=old['graded_uyvy'],chart=digest(chart),q95=a,observed_dqt=b,ratio=round(b/a,6))
        (out/f'{n}.json').write_text(json.dumps(r,indent=2)+'\n')
        print('PASS',n,a,b,b/a,flush=True)
def main():
    assert __debug__
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='s38rate-') as tmp:
        work=Path(tmp)
        build(work)
        j=root/'private/organization/s37-tests/decode/jpeg-10'
        if (work/'jpeg-10').exists():j=work/'jpeg-10'
        subprocess.run(['gcc','-O3','-Wall','-Werror','-I',j,here/'rate.c',j/'.libs/libjpeg.a','-lm','-o',work/'rate'],check=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda n:case(work,n),frames))
    a,b=[sum(read(out/f'{n}.json')[k] for n in frames) for k in ('q95','observed_dqt')]
    r=dict(frames=frames,q95=a,observed_dqt=b,ratio=round(b/a,6),extra=round((b/a-1)*100,4),hardware_timing=False)
    (out/'summary.json').write_text(json.dumps(r,indent=2)+'\n')
    print(r)
if __name__=='__main__':main()
