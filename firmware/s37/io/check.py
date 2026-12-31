#!/usr/bin/env python3
"""Build the real S32 + S37 file paths against the RAM-only Canon FIO simulator."""
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from subprocess import run
import argparse
import apply as s37
del sys.modules['apply']
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'firmware/s32/io'))
import test as lab
def harness():
    s=lab.harness()
    def edit(a,b):
        nonlocal s
        s=lab.once(s,a,b)
    edit('static void trace_free(void *p)', '''static unsigned char *carry;
static unsigned joined,deny,region;
static void trace_free(void *p)''')
    edit('    if (!p) return;\n    unsigned i=0;', '''    if (!p) return;
    if (p==carry) {free(carry);carry=NULL;return;}
    unsigned i=0;''')
    edit('    if (i>=2) ++dropped;', '''    if (i>=2) ++dropped;
    if (joined&(1u<<i)) {++dropped;pages[i+1]=NULL;joined^=1u<<i;}''')
    edit('    CHECK(role==ST_RT_LAB && flags==(MEM_DMA|MEM_LAB_PIN));','''    CHECK(role==ST_RT_LAB && flags==(MEM_DMA|MEM_LAB_PIN));
    if (n==1024) {CHECK(page_count==2 && !carry);return deny?NULL:(carry=malloc(1024));}''')
    edit('    CHECK(page_count<8 && n==allocated);','''    if (n==2*allocated && page_count+2<=requested) {
        CHECK(page_count<=6);
        unsigned char *p=malloc(n);
        joined|=1u<<page_count;
        pages[page_count++]=p;pages[page_count++]=p+allocated;
        peak_extra+=2;
        return p;
    }
    if (n==2*allocated) return NULL;
    CHECK(page_count<8 && n==allocated);''')
    edit('    if (fallback) return 57344+2049;', '''    if (region && page_count>=2) return region;
    if (fallback) return 57344+2049;''')
    edit('    if (physical) return physical-(int)(page_count*allocated);','    if (physical) return physical-(int)(page_count*allocated)-(carry?1024:0);')
    edit('CHECK((i==0 && pages[1]==pool+allocated && scenario!=SPLIT) ||','CHECK((joined&(1u<<i)) || (i==0 && pages[1]==pool+allocated && scenario!=SPLIT) ||')
    edit('unsigned cr_build_src_us,cr_shift_bytes,cr_align; } lab_diag;', 'unsigned cr_build_src_us,cr_shift_bytes,cr_align,io37[10]; } lab_diag;')
    edit('    printf("%s: %d, %u renames, %u KiB','    CHECK(!joined && !carry);\n    printf("%s: %d, %u renames, %u KiB')
    edit('    if (!inject && page_count>=6 && dst==pages[5]) {','''    if (!inject && dst==pages[4] && n==2*allocated) {
        if (files[active].writing) {
            if (exercise==201) {++inject;--n;}
            if (exercise==202) {++inject;dst[n-1]^=1;}
            if (exercise==203) {++inject;dst[n-1]^=1;pause_next=1;}
            if (exercise==204) {++inject;stopped=1;}
            if (exercise==205) {++inject;delay=250000;progress_time+=250;}
        } else {
            if (exercise==206) {++inject;--n;}
            if (exercise==207) {++inject;dst[n-1]^=1;}
            if (exercise==208) {++inject;dst[n-1]^=1;pause_next=1;}
            if (exercise==209) {++inject;stopped=1;}
        }
    }
    if (!inject && page_count>=6 && dst==pages[5]) {''')
    edit('    if (n>allocated && !inject && src==pool) {','''    if (!inject && src==pages[2] && n==2*allocated) {
        if (exercise==210) {++inject;--n;}
        if (exercise==211) {++inject;pause_next=1;}
        if (exercise==212) {++inject;stopped=1;}
    }
    if (n>allocated && !inject && src==pool) {''')
    edit('    for (unsigned cap=8192;cap<=65536;cap*=2) {\n        scenario=BASE;',r'''
    studio_lab_io=0;
    physical=(2025+128)*1024;
    for (int k=0;k<2;k++) {
        region=(k?101:137)*1024;
        one(SUCCESS,65536,CR_SAVED,"AUTO");
        CHECK(!memcmp(candidate,expected.data,total));
        CHECK(obs.write_bytes==total && obs.verify_bytes==total);
        CHECK(lab_diag.cr_pages==8);
        printf("I/O %u %u %u %u %u %u %u %u %u %u\n",region,obs.reads,obs.writes,obs.verify_count,
           obs.verify_reads,obs.switches,obs.check_switch,obs.write_bytes,obs.verify_bytes,lab_diag.io37[4]);
#if defined(S37_CR_METRICS) && ALIGN_BUILD
        CHECK(obs.reads==lab_diag.io37[0]+1 && obs.writes==lab_diag.io37[1]);
        CHECK(obs.verify_count==lab_diag.io37[2]+1 && obs.verify_reads==lab_diag.io37[3]);
        CHECK(lab_diag.io37[4]+11>obs.writes);
#endif
    }
    region=physical=0;
#if defined(S37_CR_METRICS) && ALIGN_BUILD
    if (atoi(argv[4])) {
        deny=1;
        one(SUCCESS,65536,CR_SAVED,"NO CARRY");
        CHECK(!memcmp(candidate,expected.data,total));
        deny=0;
        for (exercise=201;exercise<=212;exercise++) {
            int status=(exercise==201 || exercise==210) ? CR_IO :
                (exercise==202 || exercise==206 || exercise==207)?CR_VERIFY:
                (exercise==204 || exercise==209 || exercise==212)?-1:CR_SAVED;
            one(SUCCESS,65536,status,"INJECT S37");
            CHECK(inject==1);
            if (exercise==205) CHECK(lab_diag.cr_trimmed==2 && lab_diag.io37[5]);
            if (status==CR_SAVED) CHECK(!memcmp(candidate,expected.data,total));
            else CHECK(!renames);
        }
        exercise=0;
    }
#endif
    studio_lab_io=4;
    for (unsigned cap=8192;cap<=65536;cap*=2) {
        scenario=BASE;''')
    return s
def build(d,version,code,align=1):
    files=lab.files()
    if version:files=s37.patch(files)
    for name,data in files.items():(d/name).write_text(data)
    c=d/'test_io.c'
    c.write_text(code)
    out=d/'check'
    run(['gcc','-std=c99','-Wall','-Wextra','-Werror','-O2','-fno-strict-aliasing',
          '-fsanitize=address,undefined','-fno-sanitize-recover=all','-no-pie','-DOPT','-DBATCH',
          '-DWIDE=1',f'-DALIGN_BUILD={align}',*(['-DS37_CR_METRICS=1'] if version else []),
          '-I',d,'-I',lab.HERE,'-I',lab.PREV,'-I',lab.old.current.BASE/'storage',c,'-o',out],check=True)
    return out
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--smoke',action='store_true')
    p.add_argument('--no-align',action='store_true')
    p.add_argument('--no-faults',action='store_true')
    args=p.parse_args()
    cases=list(lab.fixtures(args.smoke))
    assert len(cases)==(2 if args.smoke else 21)
    with TemporaryDirectory(prefix='s37-io-') as tmp:
        for version in [0,1]:
            out=build(Path(tmp),version,harness(),int(not args.no_align))
            rows=[]
            for case in cases:
                errors=version and case[0].stem=='IMG_3166' and not args.no_faults
                r=run([out,*case,str(int(errors))],text=True,capture_output=True)
                if r.returncode:
                    print(r.stdout[-1300:],r.stderr,flush=True)
                    r.check_returncode()
                rows.append([list(map(int,row.split()[1:])) for row in r.stdout.splitlines() if row.startswith('I/O ')])
                print('OK',version,case[0].stem,'faults',int(errors),rows[-1],flush=True)
            for j in [0,1]:
                sums=[sum(col) for col in zip(*(row[j][1:] for row in rows))]
                print('TOTAL',version,rows[0][j][0],*sums,flush=True)
            if not version:
                ref=rows
            else:
                for pair,a in zip(rows,ref):
                    for x,y in zip(pair,a):
                        assert x[7:9]==y[7:9]
                        if args.no_align: assert x[:9]==y[:9]
                        else: assert x[1]<y[1] and x[2]<y[2] and x[3]<y[3]
if __name__=='__main__':main()
