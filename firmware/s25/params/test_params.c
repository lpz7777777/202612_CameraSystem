/* SPDX-License-Identifier: GPL-2.0-or-later
 * Synthetic Canon input/dispatch. Tests the C extracted by test_params.py.
 * No camera is connected; property requests only increment counters. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define COUNT(a) (sizeof(a) / sizeof((a)[0]))
#define ABS(a) ((a)<0 ? -(a) : (a))
#define MIN(a,b) ((a)<(b) ? (a) : (b))
#define COERCE(x,a,b) ((x)<(a) ? (a) : (x)>(b) ? (b) : (x))
#define IS_FAKE(e) ((e)->fake)
#define NUM_PICSTYLES 10
#define MIN_ISO (htp ? 80 : 72)
#define MAX_ISO 128
#define MAX_AE_EV 5
#define FASTEST_SHUTTER_SPEED_RAW 152
enum { SHOOTMODE_P, SHOOTMODE_TV, SHOOTMODE_AV, SHOOTMODE_M };
enum { PROP_ISO=11, PROP_WB_MODE_PH, PROP_DRIVE, PROP_AE, PROP_PICTURE_STYLE,
       PROP_APERTURE, PROP_SHUTTER, PROP_WB_MODE_LV, PROP_WBS_BA, PROP_WBS_GM };
enum { WB_AUTO, WB_SUNNY, WB_CLOUDY, WB_SHADE, WB_TUNGSTEN, WB_FLUORESCENT,
       WB_FLASH, WB_CUSTOM };
enum { AF_MODE_ONE_SHOT, AF_MODE_AI_FOCUS, AF_MODE_AI_SERVO };
enum { DRIVE_SINGLE, DRIVE_CONTINUOUS, DRIVE_SELFTIMER_REMOTE, DRIVE_SELFTIMER_2SEC,
       DRIVE_SELFTIMER_CONTINUOUS };
enum { BGMT_PRESS_LEFT=100, BGMT_UNPRESS_LEFT, BGMT_PRESS_UP, BGMT_UNPRESS_UP,
       BGMT_PRESS_RIGHT, BGMT_UNPRESS_RIGHT, BGMT_PRESS_DOWN, BGMT_UNPRESS_DOWN,
       BGMT_PRESS_SET, BGMT_UNPRESS_SET, BGMT_Q, BGMT_PRESS_HALFSHUTTER,
       BGMT_WHEEL_LEFT, BGMT_WHEEL_RIGHT, BGMT_WHEEL_UP, BGMT_WHEEL_DOWN,
       BGMT_PLAY, BGMT_INFO, BGMT_LV, BGMT_MENU, BGMT_TRASH, BGMT_TOUCH_1_FINGER,
       BGMT_TOUCH_2_FINGER, BGMT_UNTOUCH_1_FINGER, BGMT_UNTOUCH_2_FINGER,
       BGMT_PRESS_ZOOM_IN, BGMT_PRESS_ZOOM_OUT };
enum { GUIMODE_ML_MENU=3, ST_EV_PARAM_REQ, ST_EV_PARAM_DONE, ST_CH_FILM_APPLY };
enum { FILM_BROWSE, FILM_ACCEPT, FILM_CANCEL, FILM_FINISH };
struct event { int param, arg, fake; };
struct menu_entry { void (*select)(void *,int); void *priv; };
static struct {
    int raw_iso, wb_mode, wb_shift, ae, raw_picstyle, picstyle, raw_aperture,
        raw_aperture_min, raw_aperture_max, lens_id, focal_len, raw_shutter,
        wbs_ba, wbs_gm, job_state, lens_exists;
} lens_info;
volatile uint32_t studio_pop_wb_ph;
static int shutting, half, htp, halves, scalar, shooting_mode, movie, sensor_cleaning;
static int lv, LV_PAUSED, RECORDING, EXT_MONITOR_CONNECTED, dofpreview;
static int DISPLAY_IS_ON=1, dash_visible=1, CURRENT_GUI_MODE=GUIMODE_ML_MENU;
static int af_mode, pic_quality, drive_mode, menu, host, critical, film_lv_action;
static unsigned now, writes, wakes, request, confirmations, rejections;
static int value;
static int trace_id;
static unsigned trace_raw;
static unsigned signals, waits, listen;
static unsigned cli(void){ assert(!critical); critical=1; return 0; }
static void sei(unsigned flags){ assert(critical && !flags); critical=0; }
static unsigned get_ms_clock(void){ return now; }
static int is_manual_focus(void){ return 0; }
static int get_halfshutter_pressed(void){ return half; }
static int studio_film_powering_off(void){ return shutting; }
static int is_movie_mode(void){ return movie; }
static int GetCFnData(int group,int item){ assert(!group && item==1); return halves; }
int studio_pop_scalar(unsigned prop){ assert(prop); return scalar; }
int studio_popup_host(void){ return host; }
static void shoot_task_redraw(void){ assert(!critical); ++wakes; }
static int dash_ready(void){ return 1; }
static int studio_front_held(void){ return 1; }
static int panel_selected(void){ return 1; }
static int studio_menu_handoff(void){ return 0; }
static int studio_notice_active(void){ return 0; }
static int gui_menu_shown(void){ return menu; }
static void gui_open_menu(void){ menu=1; }
static void gui_stop_menu(void){ menu=0; }
static void menu_redraw(void){ assert(!critical); }
static void dash_pause(int ms){ (void)ms; }
static void dash_yield(int n){ (void)n; }
int studio_q_order;
static int relay,relayed;
static void fake_simple_button(int k){ relay=k; ++relayed; }
static void studio_rt_trace(unsigned kind,unsigned a,unsigned b)
{
    assert(!critical);
    if (kind==ST_EV_PARAM_REQ) { trace_id=a; trace_raw=b; }
    else { assert(kind==ST_EV_PARAM_DONE && (int)a==trace_id); if (b) ++confirmations; else ++rejections; }
}
static int from_key, no_channel;
static unsigned close_during;
void studio_popup_closed(void);
static void prop_request_change(unsigned p,const void *ptr,size_t n)
{
    assert(n==4 && !critical && !half && !shutting && !from_key && !movie);
    ++writes; request=p; value=*(const int *)ptr;
    if (p==close_during) { menu=0; studio_popup_closed(); }
}
static const char *studio_film_blocked(void)
{
    return half || shutting || RECORDING || movie || lens_info.job_state ? "busy" : NULL;
}
static int get_prop_picstyle_from_index(int index){ return 0x7f+index; }
static int film_lv_allowed(void){ return film_lv_action<FILM_CANCEL; }
static void studio_event_listen(unsigned ch){ assert(ch==ST_CH_FILM_APPLY); ++listen; }
static void studio_event_signal(unsigned ch){ assert(ch==ST_CH_FILM_APPLY); if (!no_channel) ++signals; }
static void studio_event_wait(unsigned ch,unsigned ms);
static void lens_set_wbs_ba(int n);
static void lens_set_wbs_gm(int n);
#include "production.inc"

static int key(int k,int arg)
{
    struct event e={.param=k,.arg=arg};
    from_key=1;
    int result=studio_pop_event(&e);
    from_key=0;
    return result;
}
static void reset(void)
{
    studio_popup_closed();
    pop_held=0;
    relay=relayed=studio_q_order=0;
    half=shutting=htp=halves=movie=RECORDING=lv=menu=0;
    lens_info.job_state=0;
    host=scalar=1;
    studio_film_busy=FILM_IDLE;
    shooting_mode=SHOOTMODE_M;
    lens_info.raw_iso=72;
    lens_info.raw_aperture_min=37; lens_info.raw_aperture_max=80;
    lens_info.raw_aperture=37;
    lens_info.lens_exists=1; lens_info.lens_id=99; lens_info.focal_len=18;
    studio_pop_wb_ph=lens_info.wb_mode=WB_AUTO;
    writes=wakes=request=confirmations=rejections=0;
    close_during=no_channel=0;
    signals=waits=listen=now=0;
    trace_id=-1;
    film_lv_action=FILM_BROWSE;
}
static void choose(int k)
{
    assert(!key(k,1));
    assert(!key(BGMT_WHEEL_RIGHT,1));
    assert(!key(BGMT_PRESS_SET,1));
    assert(!key(BGMT_UNPRESS_SET,1));
    assert(!writes && pop_pending && trace_id==pop_id && trace_raw==(unsigned)pop_wanted);
}
static void controls(void)
{
    reset();
    choose(BGMT_Q);
    assert(trace_id==POP_ISO && trace_raw==80);
    host=0; pop_tick(); assert(!writes); host=1;
    pop_tick(); assert(writes==1 && request==PROP_ISO && value==80);
    unsigned wake_count=wakes;
    studio_pop_notify(PROP_ISO,2); studio_pop_notify(PROP_APERTURE,4);
    assert(wakes==wake_count);
    /* Incomplete report and repeated keys cannot confirm or send twice. */
    studio_pop_notify(PROP_ISO,4); assert(wakes==wake_count+1);
    assert(!key(BGMT_PRESS_SET,1)); assert(!key(BGMT_WHEEL_LEFT,2));
    for (int i=0;i<5;i++) { now+=45; pop_tick(); }
    assert(writes==1 && !confirmations && pop_pending);
    lens_info.raw_iso=80; studio_pop_notify(PROP_ISO,4); pop_tick();
    assert(confirmations==1 && !rejections && !pop_pending && pop_mode==POP_GRID);
    assert(!key(BGMT_WHEEL_RIGHT,30) && pop_wanted==128);
    assert(!key(BGMT_WHEEL_LEFT,16) && pop_wanted==0);
    assert(!key(BGMT_MENU,1) && !pop_pending && writes==1);
    /* No-op selection stays write-free. */
    assert(!key(BGMT_PRESS_SET,1)); assert(!key(BGMT_PRESS_SET,1)); pop_tick();
    assert(writes==1 && confirmations==2);

    reset(); choose(BGMT_PRESS_UP); pop_tick();
    assert(writes==1 && request==PROP_WB_MODE_PH);
    studio_pop_wb_ph=WB_SUNNY; pop_tick();
    assert(writes==1 && pop_pending);
    studio_pop_notify(PROP_WB_MODE_PH,4); pop_tick();
    assert(confirmations==1 && writes==2 && request==PROP_WB_MODE_LV && pop_closing);

    reset(); choose(BGMT_PRESS_UP); now=0xfffffff0u; pop_tick();
    now+=299; pop_tick(); assert(pop_pending);
    now++; pop_tick(); assert(rejections==1 && pop_error && !pop_pending);
    studio_pop_wb_ph=WB_SUNNY; studio_pop_notify(PROP_WB_MODE_PH,4); pop_tick();
    assert(!confirmations && writes==1);
    puts("PASS quick controls: preselect, repeated SET, real echo, stale length, no-op, WB, deadline/wrap");
}
static void interrupt(void)
{
    for (int i=0;i<9;i++)
    {
        reset(); choose(BGMT_PRESS_UP); pop_tick();
        switch(i) {
            case 0: half=1; assert(key(BGMT_PRESS_HALFSHUTTER,1)); break;
            case 1: assert(!key(BGMT_MENU,1)); break;
            case 2: lv=1; break;
            case 3: scalar=0; break;
            case 4: shutting=1; break;
            case 5: shooting_mode=SHOOTMODE_AV; break;
            case 6: lens_info.job_state=1; break;
            case 7: studio_film_busy=FILM_MENU; break;
            case 8: assert(!key(BGMT_Q,1)); break;
        }
        studio_pop_wb_ph=WB_SUNNY; studio_pop_notify(PROP_WB_MODE_PH,4); pop_tick();
        assert(writes==1 && !confirmations && rejections==1 && !pop_pending);
    }
    reset(); choose(BGMT_PRESS_UP); pop_tick();
    struct pop_request stale=pop_command;
    studio_popup_closed(); menu=0; writes=0;
    choose(BGMT_Q);
    assert(pop_advance(&stale)==POP_REJECT && !writes);
    pop_tick(); studio_pop_notify(PROP_WB_MODE_PH,4); pop_tick();
    assert(writes==1 && pop_pending && request==PROP_ISO);
    lens_info.raw_iso=96; studio_pop_notify(PROP_ISO,4); pop_tick();
    assert(!confirmations && !pop_pending && pop_error);
    /* Simulate preemption in a property submission. The old transaction
     * cannot re-open its menu or issue a second completion when we return. */
    reset(); choose(BGMT_PRESS_UP); close_during=PROP_WB_MODE_PH; pop_tick();
    assert(writes==1 && !menu && pop_mode==POP_OFF && rejections==1 && !pop_pending);
    reset(); choose(BGMT_PRESS_UP); pop_tick(); close_during=PROP_WB_MODE_LV;
    studio_pop_wb_ph=WB_SUNNY; studio_pop_notify(PROP_WB_MODE_PH,4); pop_tick();
    assert(writes==2 && !menu && pop_mode==POP_OFF && rejections==1 && !confirmations);
    puts("PASS quick controls: half-press, cancellation, shutdown, LV, mode switch, film busy, old session, external changes");
}
static void aperture(void)
{
    reset(); shooting_mode=SHOOTMODE_AV;
    assert(!key(BGMT_Q,1)); assert(!key(BGMT_PRESS_UP,1)); assert(pop_id==POP_AV);
    assert(!key(BGMT_WHEEL_RIGHT,1) && pop_wanted==40);
    assert(!key(BGMT_PRESS_SET,1));
    lens_info.focal_len=135; lens_info.raw_aperture_min=48;
    lens_info.raw_aperture_max=91; lens_info.raw_aperture=48;
    pop_tick(); assert(!writes && pop_error);
    assert(!key(BGMT_WHEEL_RIGHT,1) && pop_wanted==51);
    assert(!key(BGMT_PRESS_SET,1)); pop_tick();
    assert(writes==1 && request==PROP_APERTURE && value==51);
    lens_info.raw_aperture=51; ++lens_info.lens_id;
    studio_pop_notify(PROP_APERTURE,4); pop_tick(); assert(!confirmations && pop_error);
    assert(!key(BGMT_WHEEL_RIGHT,1) && pop_wanted==53);
    assert(!key(BGMT_PRESS_SET,1)); pop_tick();
    lens_info.raw_aperture=53; studio_pop_notify(PROP_APERTURE,4); pop_tick();
    assert(confirmations==1 && pop_mode==POP_GRID && writes==2);
    for (halves=0;halves<2;halves++)
    {
        assert(pop_count(POP_TV)==(halves ? 35 : 52));
        assert(pop_count(POP_EC)==(halves ? 21 : 31));
        for (int index=0;index<pop_count(POP_AV);index++)
        {
            lens_info.raw_aperture=pop_raw_at(POP_AV,index);
            assert(pop_current(POP_AV)==index);
        }
    }
    lens_info.lens_exists=0;
    assert(!pop_can_set(POP_AV) && !pop_count(POP_AV));
    assert(!pop_can_set(POP_QUALITY) && !pop_can_set(POP_AF));
    puts("PASS synthetic 18-135mm reports: zoom before SET delivery, lens replacement, rebase, 1/2 and 1/3 EV, no lens");
}
enum { NORMAL, STALE, NO_WAKE, NO_ACK, CANCEL, POWER, HALF, UNSTABLE };
static int scenario;
static void style_select(void *priv,int delta)
{
    (void)priv;
    ++writes; lens_info.picstyle+=delta;
    if (scenario!=NO_ACK) lens_info.raw_picstyle=get_prop_picstyle_from_index(lens_info.picstyle);
    if (scenario==POWER) shutting=1;
    if (scenario==HALF) half=1;
    studio_pop_notify(PROP_PICTURE_STYLE,4);
}
static void lens_set_wbs_ba(int n)
{
    assert(!half && !shutting); ++writes; lens_info.wbs_ba=n;
    studio_pop_notify(PROP_WBS_BA,4);
}
static void lens_set_wbs_gm(int n)
{
    assert(!half && !shutting); ++writes; lens_info.wbs_gm=n;
    studio_pop_notify(PROP_WBS_GM,4);
}
static void studio_event_wait(unsigned ch,unsigned ms)
{
    assert(studio_film_waiting && ch==ST_CH_FILM_APPLY && ms>0 && ms<=50 && waits<60);
    ++waits;
    if (scenario==STALE && waits<=3) return;
    if (scenario==CANCEL) film_lv_action=FILM_CANCEL;
    if (scenario==UNSTABLE && waits<=2) lens_info.wbs_ba=waits==1?1:2;
    now+=ms;
}
static void film(void)
{
    struct menu_entry style={.select=style_select};
    struct studio_film_settings target={3,2,-1};
    for (scenario=NORMAL;scenario<=UNSTABLE;scenario++)
    {
        reset(); studio_film_busy=FILM_LIVE;
        no_channel=(scenario==NO_WAKE);
        lens_info.picstyle=2; lens_info.raw_picstyle=get_prop_picstyle_from_index(2);
        lens_info.wbs_ba=lens_info.wbs_gm=0;
        unsigned start=now=0xfffffff0u;
        int ok=studio_film_apply(target,&style,film_lv_allowed);
        assert(listen==1 && !studio_film_waiting && signals==(no_channel ? 0 : writes));
        assert(ok==(scenario==NORMAL || scenario==STALE || scenario==NO_WAKE || scenario==UNSTABLE));
        assert(writes==((scenario==POWER || scenario==HALF)?1:3));
        if (scenario==NO_ACK) assert(now-start==1000);
        if (scenario==CANCEL) assert(now-start==25);
        if (scenario==POWER) assert(!waits);
        if (scenario==STALE) assert(now-start>=25 && waits==4);
        if (scenario==UNSTABLE) assert(now-start>=75);
        unsigned old=signals;
        studio_pop_notify(PROP_PICTURE_STYLE,4);
        assert(old==signals);
    }
    puts("PASS film worker: property wake, bounded fallback, stable triple, cancellation, timeout, half-press, shutdown");
}
/* All 7P6 legal layouts and every corrupt 18-bit layout. No key may
 * change an unrelated exposure value, even with an outstanding request. */
static void test_s25_popup(void)
{
    unsigned valid=0;
    for (unsigned raw=0;raw<1u<<18;raw++)
    {
        if (!pop_order(raw)) continue;
        valid++;
        reset();
        studio_q_order=raw;
        assert(!key(BGMT_Q,1));
        unsigned used=0;
        const int move[]={BGMT_PRESS_RIGHT,BGMT_PRESS_RIGHT,BGMT_PRESS_DOWN,BGMT_PRESS_LEFT,BGMT_PRESS_LEFT,BGMT_PRESS_UP};
        const int order[]={0,1,2,5,4,3};
        for (int j=0;j<6;j++)
        {
            assert(pop_id<=POP_STYLE && !(used&(1u<<pop_id)));
            assert(pop_id==(int)((raw>>(3*order[j]))&7));
            used|=1u<<pop_id;
            assert(!key(move[j],1));
        }
        assert(pop_id==(int)(raw&7));
        assert(!key(BGMT_PRESS_UP,1) && pop_id==POP_TV);
        assert(!key(BGMT_PRESS_RIGHT,1) && pop_id==POP_AV);
        assert(!key(BGMT_PRESS_DOWN,1) && pop_id==(int)((raw>>3)&7));
        assert(!writes);
    }
    assert(valid==5040 && !pop_order(0xffffffffu));
    for (unsigned i=0;i<2;i++)
    {
        int action=i?BGMT_LV:BGMT_PLAY;
        const int entries[]={BGMT_Q,BGMT_PRESS_LEFT,BGMT_PRESS_RIGHT,BGMT_PRESS_UP,BGMT_PRESS_DOWN};
        for (unsigned j=0;j<COUNT(entries);j++)
        {
            reset();
            assert(!key(entries[j],1));
            assert(!key(BGMT_WHEEL_RIGHT,2));
            assert(!key(action,1) && !menu && pop_closing && !relayed && !writes);
            assert(!key(action,1));
            studio_popup_closed();
            studio_popup_native();
            studio_popup_native();
            assert(relayed==1 && relay==action && !writes);
        }
        for (int sent=0;sent<2;sent++)
        {
            reset(); choose(BGMT_PRESS_UP);
            if (sent) pop_tick();
            assert(!key(action,1) && !menu && !pop_pending);
            studio_popup_closed();
            studio_popup_native();
            studio_pop_wb_ph=WB_SUNNY; studio_pop_notify(PROP_WB_MODE_PH,4);
            assert(relayed==1 && relay==action && writes==(unsigned)sent);
        }
        reset(); choose(BGMT_Q);
        assert(!key(action,1));
        half=1;
        assert(key(BGMT_PRESS_HALFSHUTTER,1));
        studio_popup_closed(); studio_popup_native();
        assert(!relayed && !writes);
    }
    reset();
    puts("PASS 5040 Q layouts, PLAY/LV relay, pending SET, late confirmations, half-shutter precedence");
}

/* Exercise closing callbacks and matched releases without resetting between
 * entries. No selection is confirmed, so property writes must remain zero. */
static void repeat_quick_controls(void)
{
    const int entries[]={BGMT_Q,BGMT_PRESS_UP,BGMT_PRESS_LEFT,BGMT_PRESS_RIGHT,BGMT_PRESS_DOWN};
    const int ids[]={POP_STYLE,POP_WB,POP_DRIVE,POP_AF,POP_STYLE};
    reset();
    studio_q_order=6|(3<<3)|(4<<6)|(1<<9)|(0<<12)|(5<<15);
    unsigned expected=0;
    for (unsigned n=0;n<100;n++)
    {
        shooting_mode=n%4;
        for (unsigned j=0;j<COUNT(entries);j++)
        {
            int k=entries[j];
            assert(!key(k,1) && menu && pop_id==ids[j]);
            if (j) assert(!key(k+1,1)); /* matching direct-key release */
            assert(!key(BGMT_WHEEL_RIGHT,1+(n%16)));
            assert(!key(BGMT_WHEEL_LEFT,1+(n%16)));
            int action=(n+j)%4;
            int native=action==0 ? BGMT_PLAY : BGMT_LV;
            if (action==3)
            {
                half=1;
                assert(key(BGMT_PRESS_HALFSHUTTER,1));
            }
            else
                assert(!key(action==2 ? BGMT_Q : native,1));
            assert(!menu && !pop_pending && pop_closing);
            studio_popup_closed();
            studio_popup_native();
            studio_popup_native();
            half=0;
            if (action<2) { expected++; assert(relay==native); }
            assert((unsigned)relayed==expected && !writes && !pop_held);
            assert(!studio_popup_active() && !pop_native && !pop_closing);
            now+=17;
        }
    }
    puts("PASS 100 x (Q + four directions), paired releases, wheel bursts, PLAY/LV, half, Q exit");
    reset();
}
int main(void)
{
    test_s25_popup();
    repeat_quick_controls();
    controls(); interrupt(); aperture(); film();
    return 0;
}
