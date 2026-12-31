# SPDX-License-Identifier: GPL-2.0-or-later
"""700D.115 S21 power transition guards. Run just after tools/s20_raw.py."""
from pathlib import Path
import shutil

src = Path("src")
shutil.copyfile(Path(__file__).with_name("power_gate.inc"), src/"power_gate.inc")


def edit(name, old, new):
    p = src / name
    s = p.read_text()
    if s.count(old) != 1:
        raise RuntimeError((p, old, s.count(old)))
    p.write_text(s.replace(old, new))


# GUI events can precede PROP_TERMINATE_SHUT_REQ or be a false alarm.
# Keep the existing expiration rule. Wake sleeping consumers immediately.
edit("gui-common.c", "static int pre_shutdown_requested = 0;",
     "static volatile int pre_shutdown_requested = 0;")
edit("gui-common.c", "    return ml_shutdown_requested || pre_shutdown_requested;",
     """    extern volatile unsigned studio_lab_shutdown_kind;
    return ml_shutdown_requested || pre_shutdown_requested || studio_lab_shutdown_kind>=2;""")
edit("gui-common.c", """        #ifdef CONFIG_700D_115
        extern void studio_dashboard_suspend(void);
        studio_dashboard_suspend();
        #endif
        pre_shutdown_requested = 4;""", """        pre_shutdown_requested = 4;
        #ifdef CONFIG_700D_115
        extern void studio_lab_quiesce(unsigned kind);
        extern void studio_dashboard_suspend(void);
        studio_lab_quiesce(1);
        studio_dashboard_suspend();
        #endif""")

# Set the gate before the existing shutdown hooks. Don't change the
# disposition or acknowledgements of any Canon property or GUI event.
edit("tasks.c", "PROP_HANDLER(PROP_TERMINATE_SHUT_REQ)\n{",
     """extern void studio_lab_quiesce(unsigned kind);
PROP_HANDLER(PROP_TERMINATE_SHUT_REQ)
{
    if (buf[0]==0 || buf[0]==3) studio_lab_quiesce(2);""")
edit("tasks.c", "PROP_HANDLER(PROP_ABORT)\n{",
     """PROP_HANDLER(PROP_ABORT)
{
    if (buf[0]==1) studio_lab_quiesce(3);""")

lab="lab.inc"
where="static int lab_stopping(void) {return studio_film_powering_off() || !ml_started;}"
edit(lab, where, where+'\n#include "power_gate.inc"')

# No queued file-system work from the property callbacks. Let the current
# synchronous operation finish, then close through existing cleanup paths.
edit("runtime.inc", "if (token==lab_cancel && !rt_can_develop(commit))",
     "if (token==lab_cancel && !lab_stopping() && !rt_can_develop(commit))")
edit("lab_shot.inc", "if (n>9999 || lab_shooting || get_halfshutter_pressed()) break;",
     "if (n>9999 || lab_stopping() || lab_shooting || get_halfshutter_pressed()) break;")
edit("lab_shot.inc", "int raw_empty=empty && !lab_exists(probe);",
     "int raw_empty=empty && !lab_stopping() && !lab_exists(probe);")
edit(lab,"FILE *f=bin && io ? FIO_OpenFile(name,O_RDONLY|O_SYNC):0;",
     "FILE *f=bin && io && !lab_stopping() ? FIO_OpenFile(name,O_RDONLY|O_SYNC):0;")
edit(lab, "if (remain || hash!=LAB_CODEC_HASH) return 0;",
     "if (remain || hash!=LAB_CODEC_HASH || lab_stopping()) return 0;")
edit(lab,"while (ok && out<120 && in<240)", "while (ok && out<120 && in<240 && !lab_stopping())")
edit(lab,"if (ok && out==120)","if (ok && out==120 && !lab_stopping())")
edit(lab, "if (io->written<4 || !lab_sized(name,io->written)) return 0;",
     "if (lab_abort(io->token) || io->written<4 || !lab_sized(name,io->written)) return 0;")
edit(lab,"        if (FIO_ReadFile(f,io->dma,n)!=n) break;",
     """        lab_power_tick(get_ms_clock());
        if (lab_abort(io->token) || FIO_ReadFile(f,io->dma,n)!=n) break;""")
edit(lab,"    if (j->manual)\n    {\n        if (lab_exists(final)) return 7;",
     """    if (lab_abort(j->token)) return 7;
    if (j->manual)
    {
        if (lab_exists(final) || lab_abort(j->token)) return 7;""")
edit(lab, "    FIO_RenameFile(j->path,backup);",
     "    if (lab_abort(j->token)) return 7;\n    FIO_RenameFile(j->path,backup);")
edit(lab,"    studio_lab_state=2;\n    lab_refresh();",
     "    studio_lab_state=2;\n    lab_refresh();\n    lab_power_tick(get_ms_clock());")
edit(lab,"    if (!lab_codec()) {","    if (lab_abort(j->token)) return 8;\n    if (!lab_codec()) {")
edit(lab,"    if (!lab_jpeg.open(arena,arena_bytes,lab_read,lab_write,&io,&w,&h)) goto done;",
     """    if (lab_abort(j->token) ||
        !lab_jpeg.open(arena,arena_bytes,lab_read,lab_write,&io,&w,&h)) goto done;""")
edit(lab,"    if (!lab_reserve(&filter)) goto done;",
     "    if (lab_abort(j->token) || !lab_reserve(&filter)) goto done;")
edit(lab,"unsigned row=0,last_notice=0,last_yield=get_ms_clock(),last_power=last_yield;",
     "unsigned row=0,last_notice=0,last_yield=get_ms_clock();")
edit(lab,"        if (now-last_power>5000) {powersave_prolong();last_power=now;}",
     "        lab_power_tick(now);")
edit(lab,"    if (row!=h || !lab_jpeg.finish(arena) || !lab_flush(&io)) goto done;",
     "    if (lab_abort(j->token) || row!=h || !lab_jpeg.finish(arena) || !lab_flush(&io)) goto done;")
edit("pause.inc","    if (!lab_flush(io)) return 7;",
     "    if (!lab_flush(io) || lab_abort(token)) return 7;")
edit("pause.inc","        if (FIO_WriteFile(fp,dma,count)!=count) goto out;",
     "        if (lab_abort(token) || FIO_WriteFile(fp,dma,count)!=count) goto out;")
edit("pause.inc","    if (!lab_sized(name,f->n-head)) goto out;",
     "    if (lab_abort(token) || !lab_sized(name,f->n-head)) goto out;")
edit("pause.inc","    fp=FIO_OpenFile(name,O_RDONLY|O_SYNC);",
     "    if (lab_abort(token)) goto out;\n    fp=FIO_OpenFile(name,O_RDONLY|O_SYNC);")
edit("lab_errors.inc", "    FILE *fp=exists?FIO_OpenFile(path,O_RDWR|O_SYNC):FIO_CreateFile(path);",
     """    if (lab_abort(j->token)) return;
    FILE *fp=exists?FIO_OpenFile(path,O_RDWR|O_SYNC):FIO_CreateFile(path);""")
edit("lab_errors.inc", "if (!n || FIO_SeekSkipFile(fp,0,SEEK_END)==n) FIO_WriteFile(fp,line,strlen(line));",
     """if ((!n || FIO_SeekSkipFile(fp,0,SEEK_END)==n) && !lab_abort(j->token))
        FIO_WriteFile(fp,line,strlen(line));""")
