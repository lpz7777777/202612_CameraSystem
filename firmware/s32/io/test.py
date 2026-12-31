#!/usr/bin/env python3
"""Compare S31 and S32 using pre- and post-development pairs. Never opens a device."""
from pathlib import Path
import argparse
import importlib.util
import sys
from tempfile import TemporaryDirectory
from subprocess import run
import apply as current

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
PREV=ROOT/'firmware/s31/io'
sys.path.insert(0,str(PREV))
del sys.modules['apply']
spec=importlib.util.spec_from_file_location('s31test',PREV/'test.py')
old=importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
once=old.current.once

def files():
    ds=old.files()
    ds['stream.inc']=current.patch(ds['stream.inc'])
    ds['s32_pairs.inc']=(HERE/'pairs.inc').read_text()
    return ds

def harness():
    s=old.harness()
    def edit(a,b):
        nonlocal s
        s=once(s,a,b)
    edit('static void measure(', 'static int studio_lab_io;\nstatic void measure(')
    edit('    CHECK(!locked && (i<page_count || borrowed(p,n)) && n && n<=allocated);',
         '''    CHECK(!locked && (i<page_count || borrowed(p,n)) && n && n<=2*allocated && n<=131072);
    if (n>allocated) {
        CHECK(!studio_lab_io && !lab_diag.cr_trimmed && (lab_diag.cr_stop&64u));
        CHECK((i==0 && pages[1]==pool+allocated && scenario!=SPLIT) ||
            (borrowed(p,n) && p==(unsigned char *)(((uintptr_t)slv_canvas+BMP_VRAM_SIZE+1023)&~(uintptr_t)511)));
        if (write) CHECK(!((files[active].pos|n)&511u));
    }''')
    edit('    CHECK(lab_diag.cr_free==1530 && lab_diag.cr_stop==(mode?34u:2u));',
         '''    CHECK(lab_diag.cr_free==1530 && lab_diag.cr_stop==((mode?34u:2u)+64u*WIDE));
        printf("FIO %u %u %u %u %u %u %u %u %u %u %u %u %u\\n",lab_diag.cr_pages,
               obs.reads,obs.writes,obs.verify_count,obs.verify_reads,obs.switches,obs.check_switch,
               obs.read_bytes,obs.write_bytes,obs.verify_input,obs.verify_bytes,obs.largest,lab_diag.cr_shift_bytes);''')
    edit('CHECK(lab_diag.cr_stop==(i?3:2));','CHECK(lab_diag.cr_stop==((i?3u:2u)+64u*WIDE*(i==1)));')
    edit('    if (atoi(argv[4])) {\n        for (exercise=', '''    if (atoi(argv[4])) {
#if WIDE
#include "cases.inc"
#endif
        for (exercise=''')
    edit('    memcpy(dst,f->data+f->pos,n);','''    memcpy(dst,f->data+f->pos,n);
    if (n>allocated && !inject && files[active].writing && dst==pool) {
        if (exercise==101) {++inject;--n;}
        if (exercise==102) {++inject;dst[n/2]^=1;}
        if (exercise==103) {++inject;stopped=1;}
        if (exercise==104) {++inject;pause_next=1; dst[n/2]^=1;}
        if (exercise==105) {++inject;delay=100000;progress_time+=100;}
    }
    if (n>allocated && !inject && !files[active].writing) {
        if (exercise==109) {++inject;dst[n-1]^=1;}
        if (exercise==110) {++inject;--n;}
        if (exercise==111) {++inject;pause_next=1;dst[n-1]^=1;}
    }''')
    edit('    if (scenario==DEEP_WRITE && inject && !resumed && src==pages[3]) pause_next=1;',
         '''    if (scenario==DEEP_WRITE && inject && !resumed && src==pages[3]) pause_next=1;
    if (n>allocated && !inject && src==pool) {
        if (exercise==106) {++inject;--n;}
        if (exercise==107) {++inject;pause_next=1;}
        if (exercise==108) {++inject;stopped=1;}
    }''')
    return s

def fixtures(smoke):
    for ver in ('s27','s28','s29a'):
        card=ROOT/f'private/organization/{ver}-field/card'
        for raw in sorted((card/'ML/FILM/BACKUP/100CANON').glob('IMG_*.CR2')):
            if smoke and raw.stem!='IMG_3166':continue
            out=card/'DCIM/100CANON'/raw.name
            yield raw,out.with_suffix('.JPG'),out
    real=ROOT/'private/organization/s31-tests'
    yield real/'pre3200/IMG_3200.CR2',real/'post3200/IMG_3200.JPG',real/'post3200/IMG_3200.CR2'

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--smoke',action='store_true')
    args=ap.parse_args()
    with TemporaryDirectory(prefix='s32-pairs-') as td:
        d=Path(td)
        c=d/'pairs.c'
        c.write_text(harness())
        cases=list(fixtures(args.smoke))
        assert len(cases)==(2 if args.smoke else 21)
        for align in (1,0):
            ref=[]
            for wide,data in enumerate([old.files(),files()]):
                for k,v in data.items(): (d/k).write_text(v)
                out=d/'run'
                run(['gcc','-std=c99','-Wall','-Wextra','-Werror','-O2','-fno-strict-aliasing',
                    '-fsanitize=address,undefined','-fno-sanitize-recover=all','-no-pie','-DOPT','-DBATCH',
                    f'-DWIDE={wide}',f'-DALIGN_BUILD={align}','-I',d,'-I',HERE,'-I',PREV,
                    '-I',old.current.BASE/'storage',c,'-o',out],check=True)
                counts=[]
                for idx,(raw,jpg,post) in enumerate(cases):
                    faults=raw.stem=='IMG_3166' and wide
                    r=run([out,raw,jpg,post,str(int(faults))],text=True,capture_output=True)
                    if r.returncode:
                        print(r.stdout[-1100:],r.stderr,flush=True)
                        r.check_returncode()
                    a,b=([int(e) for e in line.split()[1:]] for line in r.stdout.splitlines() if line.startswith('FIO '))
                    assert a[0]==2 and b[0]==4
                    if not wide:ref.append((a,b))
                    else:
                        for x,y in zip((a,b),ref[idx]):
                            assert x[1]<y[1] and x[2]<y[2] and x[3]<=y[3]
                            assert x[4:11]==y[4:11] and x[11]>65536 and y[11]==65536
                            assert x[8]==x[10]==post.stat().st_size
                        assert b[3]<ref[idx][1][3]
                        print('PASS',raw.stem,'align',align,'faults',int(faults),a,b,flush=True)
                    counts.append((a,b))
                for j in (0,1):
                    print('TOTAL',align,31+wide,counts[0][j][0],
                          *(sum(r) for r in zip(*(c[j][1:11] for c in counts))),flush=True)

if __name__=='__main__':main()
