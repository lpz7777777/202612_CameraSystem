#!/usr/bin/env python3
"""Stress every possible raw splice displacement using a temporary JPEG COM before EOI."""
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
import test

def main():
    src=test.harness()
    legacy=src.index('    for (unsigned cap=8192;cap<=65536;cap*=2) {',src.index('int main('))
    # check_candidate() validates all three modified fields, compares the
    # remaining metadata, JPEG scan, old RGB and sensor stream byte by byte.
    code=src[:legacy]+r'''
    unsigned fixed=graded.len;
    CHECK(graded.data[fixed-2]==255 && graded.data[fixed-1]==217);
    graded.data=realloc(graded.data,fixed+512);
    candidate=realloc(candidate,original.len+fixed+516);
    CHECK(graded.data && candidate);
    scenario=BASE;
    budget=fallback=studio_lab_io=0;
    physical=(1530+128)*1024;
    ui_tests();
    unsigned char seen[128]={0};
    for (unsigned pad=4;pad<=512;pad+=4) {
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
        CHECK(obs.verify_bytes==total && obs.write_bytes==total);
        CHECK(!seen[((new_rgb-old_rgb)&511u)>>2]++);
    }
    for (unsigned i=0;i<128;i++) CHECK(seen[i]);
    CHECK(raw_hash==lab_sum(2166136261u,original.data,original.len));
    free(original.data);free(graded.data);free(expected.data);free(candidate);free(replacement);
    puts("PASS 128/128 word-aligned RGB displacements, JPEG bytes, RAW strips, metadata and guard sectors");
    return 0;
}
'''
    with TemporaryDirectory(prefix='s32-sweep-') as td:
        d=Path(td)
        for name,body in test.files().items(): (d/name).write_text(body)
        c=d/'sweep.c'
        c.write_text(code)
        out=d/'sweep'
        run(['gcc','-std=c99','-Wall','-Wextra','-Werror','-O2','-fno-strict-aliasing',
            '-fsanitize=address,undefined','-fno-sanitize-recover=all','-no-pie','-DOPT','-DBATCH',
            '-DWIDE=1','-DALIGN_BUILD=1','-I',d,'-I',test.HERE,'-I',test.PREV,
            '-I',test.old.current.BASE/'storage',c,'-o',out],check=True)
        sample=list(test.fixtures(True))[-1]
        assert sample[0].stem=='IMG_3200'
        result=run([out,*sample,'0'],text=True,capture_output=True)
        if result.returncode:
            print(result.stderr)
            result.check_returncode()
        print(result.stdout.splitlines()[-1])

if __name__=='__main__':main()
