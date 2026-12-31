# SPDX-License-Identifier: GPL-2.0-or-later
"""EOS 700D.115 S21. Apply after the power gate to a clean S20 tree."""
from pathlib import Path
from shutil import copyfile
root=Path(__file__).resolve().parents[1]/"firmware/s21"
src=Path('src')
for name in ('cr2_preview.inc','stream.inc','pending.inc'):
    copyfile(root/name,src/name)

def edit(path,old,new):
    p=src/path
    s=p.read_text()
    if s.count(old)!=1:raise RuntimeError((path,old,s.count(old)))
    p.write_text(s.replace(old,new))

lab='lab.inc'
shot='lab_shot.inc'
edit(lab,'unsigned token,enqueued,identity,wide,cr_mode;', '''unsigned token,enqueued,identity,wide,cr_mode;
    unsigned slot,source_bytes,source_id,restart,ready_bytes,ready_sum;''')
edit(shot,'static void lab_watch(void *unused)', '''#include "pending.inc"
static void lab_watch(void *unused)''')
edit(shot,'''        delay=500;
        if (lab_stopping()''','''        delay=500;
        if (!lab_stopping() && rt_can_develop(1))
        {
            q_poll();
            if (q_scan<Q_SLOTS && studio_lab_auto) delay=80;
        }
        if (lab_stopping()''')
edit(shot,'                    lab_enqueue(&j);','''                    q_capture(&j);
                    if (!lab_stopping()) lab_enqueue(&j);''')
edit(lab,'            lab_status(8);','''            lab_signal(LAB_WATCH);
            lab_status(8);''')

# No JPEG source held open while the owner is reviewing or deleting photos.
edit("runtime.inc",'''    if (commit && (PLAY_OR_QR_MODE || CURRENT_GUI_MODE==GUIMODE_PLAY ||
                   menu_shown || studio_menu_opening)) return 0;''','''    if (PLAY_MODE || CURRENT_GUI_MODE==GUIMODE_PLAY) return 0;
    if (commit && (PLAY_OR_QR_MODE || menu_shown || studio_menu_opening || CURRENT_GUI_MODE)) return 0;''')
edit("runtime.inc",'(!commit && (menu_shown || PLAY_OR_QR_MODE))','(!commit && (menu_shown || QR_MODE))')
edit("runtime.inc",'Keep the work alive during normal review and menu changes.', 'Pause native PLAY. Keep work alive during quick review.')
edit(lab,'unsigned written,token,checksum;', 'unsigned written,token,checksum,readpos;')
edit(lab,'    if (r>0 && io->measure)','    if (!write && r>0) io->readpos+=r;\n    if (r>0 && io->measure)')
edit(lab,'    if (!size || size>40u*1024*1024) return 5;', '''    if (!size || size>40u*1024*1024) return 5;
    if (j->slot && !j->ready_bytes && size!=j->source_bytes) return 5;''')
edit(lab,'    if (!j->manual && !lab_thumbnail','''    if (j->slot && j->identity!=j->source_id) goto done;
    if (!j->manual && !lab_thumbnail''')
edit(lab,'            int result=lab_yield(&filter,&io,j->token,tmp);','''            int closed=!j->manual && io.in;
            if (closed) { FIO_CloseFile(io.in);io.in=0; }
            int result=lab_yield(&filter,&io,j->token,tmp);
            if (!result && closed)
            {
                if (lab_abort(j->token) || !lab_sized(j->path,size) || !lab_same_photo(j))
                    {status=8;goto done;}
                io.in=FIO_OpenFile(j->path,O_RDONLY|O_SYNC);
                if (!io.in || FIO_SeekSkipFile(io.in,io.readpos,SEEK_SET)!=io.readpos)
                    {status=7;goto done;}
            }''')
edit(lab,'    status=lab_publish(j,tmp,final,size,io.written);','''    if (!lab_pause(j->token,1)) {status=8;goto done;}
    if (!q_receipt(j,io.written,io.checksum)) {status=7;goto done;}
    status=lab_publish(j,tmp,final,size,io.written);''')
edit(lab,'    if (lab_abort(j->token)) return 7;\n    FIO_RenameFile(j->path,backup);','''    if (lab_abort(j->token) || !rt_can_develop(1)) return 7;
    FIO_RenameFile(j->path,backup);''')

edit(lab,'static int lab_develop(struct lab_request *j)', '''/* On restart cr_copy verifies the complete JPEG against the receipt
 * before swapping any RAW. No second rendering of an already graded JPG. */
static int q_finish_raw(struct lab_request *j)
{
    char raw[32];
    if (!lab_pause(j->token,1) || !studio_lab_auto || !studio_lab_raw || cr_recovery ||
        !lab_sized(j->path,j->ready_bytes)) return 8;
    memcpy(raw,j->path,25);memcpy(raw+25,".CR2",5);
    if (!lab_exists(raw)) return 8;
    studio_lab_state=2;cr_progress=1;studio_lab_progress=99;
    lab_diag.paired=1;
    unsigned ms=get_ms_clock();
    lab_diag.raw=cr_develop(j,raw,j->ready_bytes,j->ready_sum);
    if (lab_diag.raw==CR_RECOVER) cr_recovery=1;
    lab_diag.raw_ms=(unsigned)get_ms_clock()-ms;
    cr_progress=0;studio_lab_progress=100;
    snprintf(lab_output,sizeof(lab_output),"%s",j->path+17);
    return 3;
}
static int lab_develop(struct lab_request *j)''')
edit(lab,'            result=lab_develop(&job);','            result=job.ready_bytes?q_finish_raw(&job):lab_develop(&job);')
edit(lab,'        lab_running=0;', '''        if (!lab_stopping() && result!=10 && lab_diag.raw!=CR_RECOVER &&
            (result==3 || result==8 || result==5 || (result==7 && lab_stage==75)))
            q_retire(&job);
        lab_running=0;''')
edit('lab_errors.inc','S20.LOG','S21.LOG')
edit('lab_errors.inc','"S20 %s','"S21 %s')
edit('lab_errors.inc','wake=%d/%d','wake=%d/%d pending=%d resume=%d')
edit('lab_errors.inc','lab_wakes[0],lab_wakes[1]);',
     'lab_wakes[0],lab_wakes[1],j->slot,j->ready_bytes?2:j->restart);')
# Delay optional art reads. The shared dashboard DMA allocation must precede
# font allocations and is not part of the JPEG developer.
edit('rbf_font.c','    studio_load_rolls();','    /* S21: load on first Film visit. */')
