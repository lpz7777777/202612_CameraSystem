#!/usr/bin/env python3
"""Run offline S30 changes on local memory files, under ASan and UBSan in WSL."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import argparse
import sys

import apply

ROOT=Path(__file__).resolve().parents[3]
S28=ROOT/'firmware/s28'
sys.path.insert(0,str(S28/'io'))
import test_io

def harness():
    text=test_io.harness()
    def edit(old,new):
        nonlocal text
        text=apply.replace(text,old,new)
    edit('unsigned cr_chunk,cr_phase[4],wait,cr_max_io_us;', '''unsigned cr_chunk,cr_phase[4],wait,cr_max_io_us;
    unsigned cr_stop,cr_pages,cr_trimmed,cr_reclaim,cr_free,cr_region,cr_build_runs,cr_verify_runs;''')
    edit('    pages[i]=NULL;', '''    pages[i]=NULL;
    while (page_count>2 && !pages[page_count-1]) --page_count;''')
    edit('static int studio_lab_max_region(void)', '''#define LAB_COMPACT 262144u
static struct lab_arena {void *first,*second; unsigned bytes;} arena;
static struct {struct lab_arena stream;} lab_spare;
static int budget,fallback,studio_lab_io=4;
static void lab_arena_drop(struct lab_arena *a)
{
    CHECK(a==&lab_spare.stream && a->first==&arena);
    *a=(struct lab_arena){0};
}
static int studio_lab_max_region(void)''')
    edit('    return scenario==FRAGMENT ?', '''    if (fallback) return 57344+2049;
    return scenario==FRAGMENT ?''')
    edit('    return scenario==LOW_FREE ?', '''    if (budget) return 1536*1024+4096+budget-(int)(page_count*allocated)
                                +(lab_spare.stream.first?0:262144);
    return scenario==LOW_FREE ?''')
    edit('        pages[0]=pool=malloc(n);','''        if (n==57344 && limit==65536) allocated=n;
        pages[0]=pool=malloc(n);''')
    edit('CHECK(allocated==(scenario==FAIL_SECOND?cap/2:cap) && ticks);',
         'CHECK(allocated==(fallback?57344:scenario==FAIL_SECOND?cap/2:cap) && ticks);')
    edit('    CHECK(hash==lab_sum(2166136261u,graded.data,graded.len));',r'''
    scenario=BASE;
    /* Model free space above the existing reserve. Do not emulate card timing. */
    for (int i=0;i<3;i++) {
        budget=4*65536+8192;
        lab_spare.stream=(struct lab_arena){&arena,0,LAB_COMPACT};
        fallback=i==2;
        studio_lab_io=i==0?4:0;
        one(SUCCESS,65536,CR_SAVED,"CACHE");
        CHECK(!memcmp(candidate,expected.data,total));
        CHECK(lab_diag.cr_pages==lab_diag.cr_batch && lab_diag.cr_pages==(i?8:4));
        CHECK(lab_diag.cr_reclaim==(i?256:0));
        CHECK(lab_diag.cr_stop==(i?3:2));
        CHECK(lab_diag.cr_build_runs==1+obs.switches/2);
        CHECK(lab_diag.cr_verify_runs==1+obs.check_switch/2);
        printf("COMPARE %u %u %u %u %u %u %u %u %u\n",allocated,lab_diag.cr_pages,obs.switches,
               obs.check_switch,obs.reads,obs.writes,obs.verify_bytes,obs.write_bytes,obs.verify_reads);
    }
    fallback=0;
    lab_spare.stream=(struct lab_arena){&arena,0,LAB_COMPACT};
    budget=6*65536+8192;
    one(SUCCESS,65536,CR_SAVED,"KEEP");
    CHECK(lab_diag.cr_pages==6 && !lab_diag.cr_reclaim && lab_spare.stream.first);
    budget=0;
    CHECK(hash==lab_sum(2166136261u,graded.data,graded.len));''')
    edit('if (success) CHECK(!memcmp(candidate,expected.data,total));','''if (scenario==V_REOPEN || scenario==DEEP_REOPEN)
                    CHECK(lab_diag.cr_trimmed==5 && lab_diag.cr_pages==8);
                if (scenario==SLOW || scenario==VERY_SLOW)
                    CHECK(lab_diag.cr_trimmed==2 && lab_diag.cr_pages==2);
                if (success) CHECK(!memcmp(candidate,expected.data,total));''')
    return text

def baseline():
    source=apply.replace(test_io.harness(),'for (unsigned cap=8192;cap<=65536;cap*=2)',
                         'requested=4; for (unsigned cap=65536;cap<=65536;cap*=2)')
    return source

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--smoke',action='store_true')
    cli.add_argument('--skip-faults',action='store_true')
    args=cli.parse_args()
    with TemporaryDirectory(prefix='s30-io-') as temp:
        tree=Path(temp)
        src=tree/'src'
        (tree/'platform/700D.115').mkdir(parents=True)
        src.mkdir()
        (src/'studio_link.inc').touch()
        for file in ('cr2_preview.inc','stream.inc','cr2_layout.h'):
            (src/file).write_bytes((apply.BASE/file).read_bytes())
        apply.apply(tree)
        apply.apply(tree)
        c=tree/'cases.c'
        c.write_text(harness())
        prior=tree/'baseline.c'
        prior.write_text(baseline())
        for align in [1,0]:
            binary=tree/'test'
            old=tree/'baseline'
            for folder,source,outfile in [(src,c,binary),(apply.BASE,prior,old)]:
                run(['gcc','-std=c99','-Wall','-Werror','-Wextra','-O2','-fno-strict-aliasing',
                     '-fsanitize=address,undefined','-fno-sanitize-recover=all','-no-pie',
                     '-DOPT','-DBATCH',f'-DALIGN_BUILD={align}','-I',folder,source,'-o',outfile],check=True)
            series=[]
            baseline_stats=[]
            for ver in ('s27','s28','s29a'):
                card=ROOT/f'private/organization/{ver}-field/card'
                for raw in sorted((card/'ML/FILM/BACKUP/100CANON').glob('IMG_*.CR2')):
                    if args.smoke and raw.stem!='IMG_3166':continue
                    out=card/'DCIM/100CANON'/raw.name
                    targets=not args.skip_faults and raw.stem=='IMG_3166'
                    result=run([binary,raw,out.with_suffix('.JPG'),out,str(int(targets))],
                               text=True,capture_output=True)
                    if result.returncode:
                        print(result.stdout[-1000:],result.stderr,flush=True)
                        result.check_returncode()
                    stats=[list(map(int,line.split()[1:])) for line in result.stdout.splitlines()
                           if line.startswith('COMPARE ')]
                    assert len(stats)==3
                    assert all(v[6]==v[7]==out.stat().st_size for v in stats)
                    assert stats[1][2]<stats[0][2] and stats[1][3]<stats[0][3]
                    reference=run([old,raw,out.with_suffix('.JPG'),out,'0'],
                                  text=True,capture_output=True,check=True)
                    line,=(row for row in reference.stdout.splitlines() if row.startswith('TRACE '))
                    # S28's storage includes are also the original S29.2 implementation.
                    row=list(map(int,line.split()[1:]))
                    counts=[row[i] for i in (1,15,4,5,8,7,6)]
                    assert counts[:3]==stats[0][2:5] and counts[4:6]==stats[0][6:8]
                    # Verification always aligns the input, even if the build did not.
                    assert counts[3]==stats[0][5]+1 and counts[6]==stats[0][8]+1
                    baseline_stats.append(counts)
                    series.append(stats)
                    print('PASS',raw.stem,'align',align,'faults',targets,stats,flush=True)
            assert len(series)==(1 if args.smoke else 20)
            print('S29.2',align,65536,4,*(sum(col) for col in zip(*baseline_stats)),flush=True)
            for i in range(3):
                totals=[sum(col) for col in zip(*(x[i][2:] for x in series))]
                print('TOTAL',align,*series[0][i][:2],*totals,flush=True)

if __name__=='__main__':
    main()
