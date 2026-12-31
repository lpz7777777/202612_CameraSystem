"""Apply S34 on a freshly built S33 tree. No card or device access."""
from pathlib import Path
import subprocess,shutil,sys,re
assert __debug__
here=Path(__file__).resolve().parent
def edit(name,old,new,count=1):
    p=Path('src')/name
    s=p.read_text()
    assert s.count(old)==count,(name,old)
    p.write_text(s.replace(old,new))
edit('studio_link.inc','S33','S34',2)
for name,file in [('watch.inc','d5_watch.inc'),('heap.inc','h33.inc'),('storage.h','s34_storage.h')]:
    shutil.copyfile(here/'probe'/name,'src/'+file)
edit('studio_ram.h','struct studio_tables {','#include "s34_storage.h"\nstruct studio_tables {')
edit('studio_ram.h','    char map[720];','    char map[720];\n    union s34_storage s34;')
edit('lab_shot.inc','        delay=500;','        delay=500;\n        if (!lab_stopping()) h34_poll();')
edit('rs_console.inc','#include "d5_watch.inc"','static int h34_enabled(void) {return rs_lab==3 && rs_keep==1 && sl_keep==2 && sl_access==2;}\n#include "d5_watch.inc"')
edit('rs_console.inc','    int ok=id==H33_ITEM ?', '    int ok=id==H34_ITEM ? h34_read(buf,off,n) :\n           id==H33_ITEM ?')
subprocess.run([sys.executable,'-B',here/'heap/apply.py'],check=True)

# Keep all task, IRQ and exported entry points in ARM. Cold private code
# is separately checked against ELF instruction-set state after linking.
for name,fns in {
    'studio_link.inc':'sl_json',
    'pending.inc':'q_poll',
    'job_control.inc':'job_process_request',
    'burst.inc':'lab_join',
    'popup_params.inc':'pop_find pop_current',
    'console.c':'console_draw'
}.items():
    p=Path('src')/name
    s=p.read_text()
    for fn in fns.split():
        rx=r'^(static (?:int|void|unsigned) )('+fn+r'\s*\()'
        s,n=re.subn(rx,r'\1__attribute__((target("thumb"))) \2',s,flags=re.M)
        assert n,(name,fn)
    p.write_text(s)
