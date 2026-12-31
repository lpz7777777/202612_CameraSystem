#!/usr/bin/env python3
"""Stress every possible raw splice displacement using a temporary JPEG COM before EOI."""
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
from fixed import harness, old as test, fixed

def main():
    src=harness()
    base_patch=test.s37.patch
    def apply(d):
        copied=base_patch(d)
        copied['cr2_preview.inc']=fixed.patch(copied['cr2_preview.inc'])
        return copied
    test.s37.patch=apply
    legacy=src.index('    for (unsigned cap=8192;cap<=65536;cap*=2) {',src.index('int main('))
    # check_candidate() validates all three modified fields, compares the
    # remaining metadata, JPEG scan, old RGB and sensor stream byte by byte.
    code=src[:legacy]+r'''
    unsigned fixed=graded.len;
    CHECK(graded.data[fixed-2]==255 && graded.data[fixed-1]==217);
    graded.data=realloc(graded.data,fixed+65536);
    candidate=realloc(candidate,original.len+fixed+65540);
    CHECK(graded.data && candidate);
    scenario=BASE;
    budget=fallback=studio_lab_io=0;
    physical=(1513+128)*1024; region=211*1024;
    ui_tests();
    unsigned char seen[128]={0};
    const unsigned edge[]={0,4,508,512,516,4092,4096,4100,32764,32768,32772,
        65536-4096,65536-516,65536-512,65536-508,65536-4};
    unsigned base=new_rgb;
    for (unsigned j=0;j<128+sizeof(edge)/sizeof(*edge);j++) {
        unsigned pad=j<128 ? (j+1)*4 : 4+((edge[j-128]-base-4)&65535u);
        unsigned char *p=graded.data+fixed-2;
        p[0]=255;p[1]=254;
        p[2]=(pad-2)>>8;p[3]=(pad-2)&255;
        memset(p+4,37,pad-4);
        p[pad]=255;p[pad+1]=217;
        graded.len=fixed+pad;
        vlen=graded.len-skip+2;
        new_rgb=(old_pos+vlen+3u)&~3u;
        new_raw=new_rgb+1746360u;
        total=new_rgb+original.len-old_rgb;
        hash=lab_sum(2166136261u,graded.data,graded.len);
        one(SUCCESS,65536,CR_SAVED,"PAIR SWEPT");
        guard_test();
        CHECK(lab_diag.cr_stop==98 && lab_diag.cr_pages==4);
        CHECK(lab_diag.cr_free==1513 && lab_diag.cr_region==211 && alloc_calls==1);
        CHECK(obs.verify_bytes==total && obs.write_bytes==total);
        if (j<128) CHECK(!seen[((new_rgb-old_rgb)&511u)>>2]++);
        else CHECK((new_rgb&65535u)==edge[j-128]);
    }
    for (unsigned i=0;i<128;i++) CHECK(seen[i]);
    CHECK(raw_hash==lab_sum(2166136261u,original.data,original.len));
    free(original.data);free(graded.data);free(expected.data);free(candidate);free(replacement);
    puts("PASS 128/128 word-aligned RGB displacements, 16/16 page boundaries, JPEG bytes, RAW strips, metadata and guard sectors");
    return 0;
}
'''
    with TemporaryDirectory(prefix='s37a-sweep-') as td:
        d=Path(td)
        out=test.build(d,1,code)
        sample=list(test.lab.fixtures(True))[-1]
        assert sample[0].stem=='IMG_3200'
        result=run([out,*sample,'0'],text=True,capture_output=True)
        if result.returncode:
            print(result.stderr)
            result.check_returncode()
        print(result.stdout.splitlines()[-1])

if __name__=='__main__':main()
