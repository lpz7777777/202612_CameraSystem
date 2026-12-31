"""S33 only. Run in a fresh S32 working tree from tools/build_link.sh."""
from pathlib import Path
import os,shutil,subprocess,sys
root=Path(__file__).resolve().parent
def edit(name,old,new,count=1):
    p=Path('src')/name
    s=p.read_text()
    assert s.count(old)==count,(name,old)
    p.write_text(s.replace(old,new))

assert __debug__
edit('studio_link.inc','S32','S33',2)
shutil.copyfile(root/'probe/watch.inc','src/d5_watch.inc')
shutil.copyfile(root/'probe/heap.inc','src/h33.inc')
edit('lab_shot.inc','static volatile unsigned lab_raw_mode;', 'static volatile unsigned lab_raw_mode;\n#include "h33.inc"')
edit('lab_shot.inc','        ++lab_job_serial;',"""        ++lab_job_serial;
        if (h33_armed && lab_job_serial==h33.serial) h33.start_free=GetFreeMemForMalloc();""")
edit('lab_shot.inc','        lab_job_done=lab_job_serial;',"""        lab_job_done=lab_job_serial;
        if (h33_armed && lab_job_serial==h33.serial) h33.end_free=GetFreeMemForMalloc();""")
edit('lab_shot.inc','        delay=500;',"""        delay=500;
        if (h33_armed && lab_job_done==h33.serial && !lab_shooting) h33_mark(1);""")
edit('lab.inc','        lab_active_number=lab_number(&job);',"""        lab_active_number=lab_number(&job);
        if (h33_armed && lab_job_done==h33.serial && lab_active_number &&
            lab_active_number==h33.before%9999+1 && !job.manual) {
            h33.file=lab_active_number;
            h33_mark(2);
        }""")
edit('lab.inc','static int __attribute__((target("thumb"))) lab_develop(', 'static unsigned lab_number(const struct lab_request *j);\nstatic int __attribute__((target("thumb"))) lab_develop(')
for i,anchor in enumerate(['    if (!lab_jpeg.init(filter.work','    lab_publishing=1;',
                            '    lab_diag.publish+=','        lab_handoff();\n        lab_wait=0;',
                            '        lab_remember(&job,result);'],3):
    indent=' '*(8 if i>=6 else 4)
    ins=indent+f'if (h33_armed && h33.file && h33.file==lab_active_number && h33.serial==lab_job_done) h33_mark({i});'
    if i<6: ins=ins.replace('lab_active_number','lab_number(j)')
    edit('lab.inc',anchor,anchor+'\n'+ins if i==7 else ins+'\n'+anchor)
edit('rs_console.inc','int ok=id==D5_ITEM ?', '''int ok=id==H33_ITEM ? (rs_lab==3 && rs_keep && sl_keep==2 && h33_read(buf,off,n,rs_seq)) :
           id==D5_ITEM ?''')
edit('rs_worker.inc','        rs_last_grant=now;',"""        if (rs_lab==3) h33_start(rs_seq);
        rs_last_grant=now;""")
subprocess.run([sys.executable,'-B',root/'heap/apply.py'],check=True)
if os.getenv('STUDIO33_PILOT')!='1':
    subprocess.run([sys.executable,'-B',root/'accel/apply.py'],check=True)
