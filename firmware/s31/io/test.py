#!/usr/bin/env python3
"""S31 idle DMA lease regression, WSL only, no USB, no camera media."""
import argparse
import importlib.util
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import sys
import apply as current

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
prior=ROOT/'firmware/s30/io'
sys.path.insert(0,str(prior))
del sys.modules['apply']
spec=importlib.util.spec_from_file_location('s30test',prior/'test.py')
old=importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)

def harness():
    s=old.harness()
    def edit(a,b):
        nonlocal s
        s=current.once(s,a,b)
    edit('static void measure(', '#include "ui.inc"\nstatic void measure(')
    edit('    CHECK(i<page_count && n && n<=allocated);',
         '    CHECK(!locked && (i<page_count || borrowed(p,n)) && n && n<=allocated);')
    edit('    if (budget) return', '    if (physical) return physical-(int)(page_count*allocated);\n    if (budget) return')
    edit('    memcpy(dst,f->data+f->pos,n);','''    memcpy(dst,f->data+f->pos,n);
    if (borrowed(dst,n)) {
        lent_reads++;
        if (!inject && files[active].writing) {
            if (exercise==SHORT_TAIL) { ++inject;--n; }
            if (exercise==BAD_TAIL) { ++inject;dst[n/2]^=1; }
            if (exercise==STOP_TAIL) { ++inject;stopped=1; }
            if (exercise==MENU_TAIL) { ++inject;menu_shown=1; }
            if (exercise==LIVE_TAIL) { ++inject;lv=1; }
            if (exercise==PAUSE_TAIL) { ++inject;pause_next=1; }
            if (exercise==SLOW_TAIL) { ++inject;delay=250000;progress_time+=250; }
        } else if (!inject) {
            if (exercise==VERIFY_TAIL) { ++inject;dst[n/2]^=1; }
            if (exercise==VERIFY_MENU) { ++inject;menu_shown=1; }
            if (exercise==VERIFY_STOP) { ++inject;stopped=1; }
        }
    }''')
    edit('    measure(1,src,n);','''    measure(1,src,n);
    if (borrowed(src,n) && exercise==WRITE_TAIL && !inject) {++inject;--n;}''')
    edit('static int lab_pause(unsigned token,int commit)\n{',
         'static int lab_pause(unsigned token,int commit)\n{\n    CHECK(!studio_cr_tail_active());')
    edit('    CHECK(hash==lab_sum(2166136261u,graded.data,graded.len));',
         (HERE/'cases.inc').read_text()+'\n    CHECK(hash==lab_sum(2166136261u,graded.data,graded.len));')
    return s

def files():
    originals=old.apply.sources()
    originals['studio_lv_shared.inc']=(current.BASE/'display/studio_lv_shared.inc').read_text()
    originals['studio_lv_filter.inc']=(current.BASE/'controls/studio_lv_filter.inc').read_text()
    return current.patch(originals)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--smoke',action='store_true')
    args=ap.parse_args()
    with TemporaryDirectory(prefix='s31io-') as td:
        d=Path(td)
        for file,txt in files().items():
            (d/file).write_text(txt)
        c=d/'loan.c'
        c.write_text(harness())
        cases=[]
        for ver in ('s27','s28','s29a'):
            card=ROOT/f'private/organization/{ver}-field/card'
            for raw in sorted((card/'ML/FILM/BACKUP/100CANON').glob('IMG_*.CR2')):
                if args.smoke and raw.stem!='IMG_3166': continue
                out=card/'DCIM/100CANON'/raw.name
                cases.append((raw,out.with_suffix('.JPG'),out))
        assert len(cases)==(1 if args.smoke else 20)
        for align in (1,0):
            exe=d/'run'
            run(['gcc','-std=c99','-Wall','-Wextra','-Werror','-O2','-fno-strict-aliasing',
                 '-fsanitize=address,undefined','-fno-sanitize-recover=all','-no-pie',
                 '-DOPT','-DBATCH',f'-DALIGN_BUILD={align}','-I',d,'-I',HERE,'-I',current.BASE/'storage',c,'-o',exe],check=True)
            rows=[]
            for raw,jpg,out in cases:
                full=raw.stem=='IMG_3166'
                p=run([exe,raw,jpg,out,str(int(full))],text=True,capture_output=True)
                if p.returncode:
                    print(p.stdout[-1200:],p.stderr,flush=True)
                    p.check_returncode()
                a,b=(list(map(int,r.split()[1:])) for r in p.stdout.splitlines() if r.startswith('S31 '))
                assert a[0]==2 and b[0]==4 and a[5:]==b[5:] and all(x>y for x,y in zip(a[1:5],b[1:5]))
                rows.append((a,b))
                print('PASS',raw.stem,'align',align,'faults',int(full),a,b,flush=True)
            for idx in (0,1):
                print('TOTAL',align,rows[0][idx][0],*[sum(c) for c in zip(*(s[idx][1:] for s in rows))],flush=True)

if __name__=='__main__': main()
