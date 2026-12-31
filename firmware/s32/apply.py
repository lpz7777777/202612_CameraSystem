"""Add S32 only on a freshly generated S31 tree."""
from pathlib import Path
import os,shutil,subprocess,sys
root=Path(__file__).resolve().parent
def edit(name,old,new,count=1):
    p=Path('src')/name
    s=p.read_text()
    assert s.count(old)==count,(name,old)
    p.write_text(s.replace(old,new))
edit('studio_link.inc','S31','S32',2)
shutil.copyfile(root/'probe/watch.inc','src/d5_watch.inc')
c='rs_console.inc'
edit(c,'static unsigned rs_request(', '#include "d5_watch.inc"\nstatic unsigned rs_request(')
edit(c,'id>10','id>11')
edit(c,'(id==9 && rs_lab!=2)', '(id==9 && rs_lab!=2) || (id==11 && (rs_lab!=3 || !rs_keep || sl_keep!=2))')
edit(c,'int ok=id==0 ?', 'int ok=id==D5_ITEM ? d5_read(buf,off,n,token) : id==0 ?')
edit('rs_worker.inc','if (op==10)','if (op==10 || op==11)')
edit('rs_worker.inc','        rs_last_grant=now;',"""        if (op==11 && !d5_begin(rs_seq)) return 3;
        rs_last_grant=now;""")
if os.getenv('STUDIO32_PILOT')!='1':
    for patch in ('io','accel'):
        subprocess.run([sys.executable,'-B',root/patch/'apply.py'],check=True)

# Retain ARM at task, PTP, IRQ and module boundaries. Reduce resident code
# for internal control, geometry, diagnostics and setup only.
import re
for name,functions in {
    'studio_link_io.inc':'sl_request',
    'rs_console.inc':'rs_request',
    'lab_errors.inc':'lab_record',
    'studio_ui.inc':'st_symbol studio_draw_menus',
    'reclaim.inc':'studio_menu_art',
    'panel.inc':'panel_render',
    'popup_paint.inc':'pop_paint_lower',
    'chdk-dng.c':'create_dng_header',
}.items():
    p=Path('src')/name
    t=p.read_text()
    for fn in functions.split():
        pattern=r'^(static (?:int|unsigned|void) )('+fn+r'\s*\()'
        t,n=re.subn(pattern,r'\1__attribute__((target("thumb"))) \2',t,flags=re.M)
        assert n,(name,fn)
    p.write_text(t)
