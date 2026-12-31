#!/usr/bin/env python3
"""Use real archived 700D pairs and the S37 FIO simulator, with no USB or SD I/O."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from subprocess import run
import apply as fixed
del sys.modules['apply']
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'s37/io'))
import check as old

def harness():
    s=old.harness()
    def edit(a,b):
        nonlocal s
        s=old.lab.once(s,a,b)
    edit('static unsigned joined,deny,region;', '''static unsigned joined,deny,region;
static int lab_running=1, task37=41;
static int get_current_task_id(void) {return task37;}
static struct report37 {unsigned lo,carry37[256],hi;} table37={.lo=0x1234,.hi=0x5678};
static struct report37 *tables(void) { return deny?NULL:&table37; }
#define studio_tables tables()
#define st35 (*studio_tables)
static unsigned expect_claimed;''')
    edit('    if (n==1024) {CHECK(page_count==2 && !carry);return deny?NULL:(carry=malloc(1024));}',
         '    CHECK(n!=1024);')
    edit('    CHECK(!joined && !carry);','''    CHECK(!joined && !carry && cr37_claimed==expect_claimed);
    CHECK(table37.lo==0x1234 && table37.hi==0x5678);''')
    edit('    CHECK(argc==5);','    cr37_worker=task37;\n    CHECK(argc==5);')
    edit('    physical=(1530+128)*1024;\n    ui_tests();', r'''    physical=(1513+128)*1024;
    region=211*1024;
    ui_tests();
    unsigned slow=0;
    for (int i=0;i<7;i++) {
        deny=i==0; task37=i==1?42:41; lab_running=i!=2;
        cr37_worker=i==3?0:41;
        cr37_claimed=expect_claimed=(i==4);
        for (unsigned j=0;j<256;j++) table37.carry37[j]=0x12345678;
        if (i==6) CHECK(studio_art_take(4096));
        one(SUCCESS,65536,CR_SAVED,"1513K");
        if (i==6) studio_art_release();
        guard_test();
        CHECK(!memcmp(candidate,expected.data,total));
        CHECK(lab_diag.cr_free==1513 && lab_diag.cr_region==211 && alloc_calls==1);
        CHECK(lab_diag.cr_batch==(i==6?2u:4u) && lab_diag.cr_pages==lab_diag.cr_batch);
        CHECK(obs.verify_bytes==total && obs.write_bytes==total);
        unsigned touched=0;
        for (unsigned j=0;j<256;j++) touched+=table37.carry37[j]!=0x12345678u;
        if (i<5) {
            CHECK(!touched);
            if (!i) slow=lab_diag.io37[4];
            else CHECK(slow==lab_diag.io37[4]);
        } else CHECK(touched && lab_diag.io37[4]>slow && lab_diag.io37[4]+12>=obs.writes);
        printf("FIXED %d %u %u %u %u %u %u\n",i,lab_diag.cr_pages,obs.reads,obs.writes,
            lab_diag.io37[4],obs.verify_bytes,touched);
    }
    region=0;
    physical=(1530+128)*1024;''')
    return s

def main():
    real=old.s37.patch
    def patch(d):
        copied=real(d)
        copied['cr2_preview.inc']=fixed.patch(copied['cr2_preview.inc'])
        return copied
    old.s37.patch=patch
    with TemporaryDirectory(prefix='s37a-fixed-') as tmp:
        out=old.build(Path(tmp),1,harness())
        cases=list(old.lab.fixtures('--full' not in sys.argv))
        for raw,jpg,post in cases:
            r=run([out,raw,jpg,post,str(int(raw.stem=='IMG_3166'))],text=True,capture_output=True)
            if r.returncode:
                print(r.stdout[-1000:],r.stderr)
                r.check_returncode()
            print(raw.stem,' '.join(x for x in r.stdout.splitlines() if x.startswith('FIXED ')),flush=True)
        print('PASS',len(cases),'photographs, 1513 KiB free / 211 KiB largest, table and owner gates, no heap request, guards, release on faults')
if __name__=='__main__':main()
