"""S31 on a fresh 700D.115 S30.2 tree. No camera or card access."""
from pathlib import Path
import subprocess,sys
root=Path(__file__).resolve().parent
def edit(name,old,new,count=1):
    f=Path('src')/name
    s=f.read_text()
    assert s.count(old)==count,(name,old,s.count(old))
    f.write_text(s.replace(old,new))
assert Path("platform/700D.115/internals.h").is_file()
t='studio_link.inc'
edit(t,'S30.2','S31',2)
edit(t,'#define SL_JSON       640u','#define SL_JSON       768u')
edit(t,'static void sl_set_mode(unsigned mode,unsigned now)','''static CONFIG_INT("studio.usb.capture",rs_keep,0);
static unsigned rs_last_grant;
static void rs_revoke(void)
{
    unsigned key=cli();
    rs_lab=studio_lab_frame=0;
    if (rs_keep) {rs_keep=0;config_dirty=1;}
    sei(key);
}
static void sl_set_mode(unsigned mode,unsigned now)''')
edit(t,'    if (sl_keep!=1 && sl_keep!=2)', '''    if (sl_keep!=2 || rs_keep!=1) rs_keep=0;
    if (sl_keep!=1 && sl_keep!=2)''')
edit(t,'\n    sl_set_mode(sl_keep,get_ms_clock());','''\n    sl_set_mode(sl_keep,get_ms_clock());
    if (rs_keep==1 && sl_access==2) rs_lab=3;''',1)
edit(t,'    sl_disable();','    sl_disable();\n    rs_revoke();')
edit(t,r'\"io\":%d}',r'\"io\":%d,\"small\":%d,\"wait\":%d,\"stage\":%d,\"tries\":%d}')
edit(t,'file_number:0,sl_fault);','file_number:0,sl_fault,GetFreeMemForMalloc(),lab_wait,lab_stage,lab_diag.tries);')
c='rs_console.inc'
edit(c,'    unsigned mode=0;','    if (rs_keep || rs_lab==3) {rs_revoke();return;}\n    unsigned mode=0;')
edit(c,'rs_lab==2?"Shot x1"','rs_lab==3?"Test+":rs_lab==2?"Shot x1"')
edit(c,'static struct menu_entry rs_menu[]={',(root/'capture.inc').read_text()+'\nstatic struct menu_entry rs_menu[]={')
edit(c,'Until restart."}', '''Until restart."},
    {.name="USB capture",.select=rs_capture,.update=rs_capture_show,.icon_type=IT_ACTION,
     .help="SET with Upload+ to allow repeated USB shots after reboot. SET again to revoke."}''')
edit(c,'id>9','id>10')
edit(c,'(id==9 && rs_lab!=2))','''(id==9 && rs_lab!=2) ||
            (id==10 && rs_lab!=2 && !(rs_lab==3 && rs_keep==1 && sl_keep==2)))''')
edit(c,'if (id==9) rs_lab=1;', 'if ((id==9 || id==10) && rs_lab==2) rs_lab=1;')
edit('rs_worker.inc','    if (!sl_panel_on() || icu_uilock || !q_allowed()) return 3;',
     (root/'permit.inc').read_text()+'    if (!sl_panel_on() || icu_uilock || !q_allowed()) return 3;')
subprocess.run([sys.executable,'-B',root/'io/apply.py'],check=True)
subprocess.run([sys.executable,'-B',root/'accel/apply.py'],check=True)
subprocess.run([sys.executable,'-B',root/'compact.py'],check=True)
# A tethered offscreen render borrows the private dashboard. The first actual
# photo dialog after the USB lock must establish a new page and paint all data.
edit('dashboard.inc','static int dash_tick(void)\n{','''static int dash_tick(void)
{
    static int tethered;
    if ((icu_uilock & 0xffff)==95) tethered=1;
    if (tethered && !icu_uilock && !studio_menu_handoff() && !studio_popup_active() &&
        !gui_menu_shown() && dash_photo_context())
    {
        tethered=0;
        dash_refresh=1;
        dash_committed=0;
        dash_dial_budget=0;
        dash_touch=0;
        dash_settling=0;
    }''')
