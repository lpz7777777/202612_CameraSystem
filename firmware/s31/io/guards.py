#!/usr/bin/env python3
"""Exercise actual display ownership and legacy storage interruption tests offline."""
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
import shutil
import sys
import test

here=Path(__file__).resolve().parent
s28=here.parents[1]/'s28'

def screen(tmp):
    fixture=s28/'display'
    src=s28/'src/display'
    # Place the shipping surface right next to the S31 ownership include.
    shutil.copy(src/'surface.inc',tmp)
    code=(fixture/'test_display.c').read_text()
    code=test.current.once(code,'#define BMPPITCH 960','#define UNCACHEABLE(x) (x)\nstatic int defer;\n#define BMPPITCH 960')
    code=test.current.once(code,'        now+=37;', '''        uint8_t *borrowed=studio_cr_tail_take(131072);
        assert(borrowed && !((uintptr_t)borrowed&511));
        assert(!studio_art_take(100));
        memset(borrowed,n+1,131072);
        now+=37;''')
    code=test.current.once(code,'        uint8_t *scratch=studio_lv_take();',
        '''        assert(!studio_lv_take() && defer);
        for (unsigned i=0;i<131072;i++) assert(borrowed[i]==n+1);
        studio_cr_tail_release();
        assert(defer==1);
        uint8_t *scratch=studio_lv_take();''')
    code=code.replace('studio_lv_take()','studio_lv_take(&defer)')
    (tmp/'test_display.c').write_text(code)
    runner=(fixture/'test_display.py').read_text()
    runner=test.current.once(runner, "'-I', str(src)", "'-I', "+repr(str(tmp))+", '-I', str(src)")
    runner=test.current.once(runner, 'str(here/\'test_display.c\')',repr(str(tmp/'test_display.c')))
    (tmp/'screen.py').write_text(test.current.once(runner,'here = Path(__file__).resolve().parent',
        'here = Path('+repr(str(fixture))+')'))
    run([sys.executable,'-B',tmp/'screen.py'],check=True)

def failures(tmp):
    shutil.copy(s28/'src/storage/cr2_layout.h',tmp)
    runner=(s28/'test_storage.py').read_text()
    runner=test.current.once(runner,'here = Path(__file__).resolve().parent',
        'here = Path('+repr(str(s28))+')')
    runner=test.current.once(runner,"here/'src/storage'","Path("+repr(str(tmp))+")")
    runner=test.current.once(runner,"for stem in ('test_pending','test_preview_faults'):",
                              "for stem in ('test_preview_faults',):")
    (tmp/'generic.py').write_text(runner)
    run([sys.executable,'-B',tmp/'generic.py'],check=True)

if __name__=='__main__':
    with TemporaryDirectory(prefix='s31-guard-') as d:
        root=Path(d)
        for file,txt in test.files().items(): (root/file).write_text(txt)
        screen(root)
        failures(root)
