# SPDX-License-Identifier: GPL-2.0-or-later
"""Add S19 preview policy after the S18 native playback layer."""
from pathlib import Path
import shutil

src = Path("src")
root = Path(__file__).resolve().parents[1] / "firmware/s19"


def edit(name, old, new):
    path = src/name
    text = path.read_text()
    if text.count(old) != 1:
        raise RuntimeError(f"{path}: unexpected S18 code at {old}")
    path.write_text(text.replace(old, new))


# Keep explicit legacy 0 off, map legacy 1 to chooser only. Opt-in 2
# uses the same render path while composing. Use the same predicate at
# both the renderer and sync callback, including early cancellation.
edit("film_lv.inc", '''    return studio_lv_color &&
        (studio_film_busy==FILM_LIVE ? studio_preview_ready() && film_lv_action<FILM_CANCEL :
         !studio_film_busy && !gui_menu_shown() && gui_state==GUISTATE_IDLE && CURRENT_GUI_MODE<=3);''',
'''    int mode=studio_lv_color;
    if (mode!=1 && mode!=2) return 0;
    if (studio_film_busy==FILM_LIVE)
        return film_lv_action==FILM_BROWSE &&
               (!film_lv_chosen || studio_lv_applied==film_lv_requested) &&
               studio_preview_ready();
    return mode==2 && !studio_film_busy && !gui_menu_shown() &&
           gui_state==GUISTATE_IDLE && CURRENT_GUI_MODE<=3;''')
edit("studio_tools.inc", '''    { .name="LV film color", .priv=&studio_lv_color, .max=1, .icon_type=IT_BOOL,
      .help="Preview film tones on the LCD. Photo mode 1x only." },''',
'''    { .name="LV film color", .priv=&studio_lv_color, .max=2, .icon_type=IT_DICE,
      .choices=(const char *[]){"Native only","On selection","Continuous LV+"},
      .help="Use LV+ when choosing film. Continuous color may slow Live View." },''')

shutil.copyfile(root/"row.h", src/"studio_lv_row.h")
name="studio_lv_filter.inc"
edit(name,'''    unsigned now=get_ms_clock();
    if (!slv_safe() || !studio_rt_can(ST_RT_LIVE))''',
'''    /* With no Studio page in flight, normal shooting returns before any
     * clock, interrupt masking, LCD memory access or filter preparation. */
    if (!slv_alloc && !studio_lv_dialog()) return 0;
    unsigned now=get_ms_clock();
    if (!slv_safe() || !studio_rt_can(ST_RT_LIVE))''')
edit(name,'''    if (reason || !studio_lv_frames) studio_lv_status=reason;''',
'''    if (reason || !studio_lv_frames || LV_NON_PAUSED) studio_lv_status=reason;
    if (reason==SLV_OFF && LV_NON_PAUSED) studio_lv_fps10=0;''')
edit(name,'''        if ((y&15)==0 && !slv_safe()) return slv_pause(SLV_WAIT,now);
        slv_line(src+360*y,dst+360*y,slv_map);
        if (slv_stride==2)
            memcpy(dst+360*(y+1),dst+360*y,SLV_PITCH);''',
'''        if ((y&7)==0 && !slv_safe()) return slv_pause(SLV_WAIT,now);
        slv_line(src+360*y,dst+360*y,slv_map,slv_stride);''')
# Allow a slow CPU to reduce the work earlier, with hysteresis.
edit(name,'''    if (studio_lv_ms>100) slv_stride=2;
    else if (studio_lv_ms<38) slv_stride=1;''',
'''    if (studio_lv_ms>60) slv_stride=2;
    else if (studio_lv_ms<22) slv_stride=1;''')
edit("lab_errors.inc","S18.LOG","S19.LOG")
edit("lab_errors.inc","S18 %s","S19 %s")
