"""Add the session-only UI laboratory to a freshly assembled S30 tree."""
from pathlib import Path
import shutil

here=Path(__file__).resolve().parent
def edit(file,old,new):
    p=Path('src')/file
    s=p.read_text()
    assert s.count(old)==1,(file,old)
    p.write_text(s.replace(old,new))
for inc in ('console.inc','surface.inc','worker.inc','screen/panel.inc'):
    shutil.copyfile(here/inc,Path('src')/('rs_'+Path(inc).name))
io='studio_link_io.inc'
ptp='studio_link.inc'
file=Path('src')/ptp
file.write_text(file.read_text().replace('S30"','S30.1"').replace(r'S30\"',r'S30.1\"'))
edit(ptp,'static int sl_claim(void)','static volatile unsigned rs_lab,rs_seq,rs_result,rs_cmd,rs_epoch,rs_when;\nextern volatile unsigned studio_lab_frame;\nstatic int sl_claim(void)')
edit(ptp,'    sl_access=0;','    sl_access=0;rs_lab=0;studio_lab_frame=0;')
edit(ptp,'    sl_access=mode;', '    rs_lab=0;studio_lab_frame=0;\n    sl_access=mode;')
edit(ptp,'mode=sl_access=0;','{mode=sl_access=rs_lab=0;studio_lab_frame=0;}')
edit(ptp,r'\"refused\":%d}',r'''\"refused\":%d,"
        "\"lab\":%d,\"lab_seq\":%d,\"lab_result\":%d,\"lab_frame\":%d,"
        "\"gui\":%d,\"dialog\":%d,\"screen\":%d,\"locked\":%d,"
        "\"menu\":%d,\"playback\":%d,\"file\":%d}''')
edit(ptp,'studio_lab_play_refused);','''studio_lab_play_refused,
        rs_lab,rs_seq,rs_result,studio_lab_frame,gui_state,CURRENT_GUI_MODE,
        !!(DISPLAY_STATEOBJ && DISPLAY_IS_ON),icu_uilock&0xffff,!!gui_menu_shown(),!!(PLAY_MODE),
        get_shooting_card()?get_shooting_card()->file_number:0);''')
anchor='static unsigned sl_request('
edit(io,anchor,'#include "rs_panel.inc"\n#include "rs_console.inc"\n'+anchor)
edit(io,'    if (cmd<1 || cmd>5)', '''    if (cmd==6 || cmd==7) return rs_request(ctx,cmd,id,off,len,token);
    if (cmd!=1 && rs_result==1) return SL_BUSY;
    if (cmd<1 || cmd>5)''')
edit('shoot.c','#include "dashboard.inc"','#include "dashboard.inc"\n#include "rs_surface.inc"')
edit('menu.c','static struct msg_queue *menu_redraw_queue = 0;','#include "rs_worker.inc"\nstatic struct msg_queue *menu_redraw_queue = 0;')
edit('menu.c','        /* this loop will only receive redraw messages */','''        if (rs_result==1) rs_result=rs_execute(rs_cmd);
        else studio_lab_expire(!rs_lab || lv || menu_shown || ml_shutdown_requested);
        /* this loop will only receive redraw messages */''')
anchor='menu_add("Debug", sl_persistent_menu, COUNT(sl_persistent_menu));'
edit('menu.c',anchor,anchor+'\n    menu_add("Debug", rs_menu, COUNT(rs_menu));')
