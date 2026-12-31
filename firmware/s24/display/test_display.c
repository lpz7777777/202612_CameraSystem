/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host fixture. Only the two mock pages and private backing store exist.
 * The render stub gives each aperture cell a unique value; tests exercise
 * the shipping controls, copy, interlaced detection, panel map and presenter.
 */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define BMPPITCH 960
#define BMP_VRAM_SIZE (BMPPITCH*540)
#define BMP_HDMI_OFFSET (BMPPITCH*30+120)
#define MEM_LAB_PIN 1
#define MEM_DMA 2
#define BMP_LOCK(work) do { work } while (0);
#define DASH_BG 0
#define COLOR_BLACK 0
enum { PANEL_CLASSIC, PANEL_IRIS, PANEL_ROLL, PANEL_RIDGE };
enum { ST_RT_CANON, ST_RT_DASH, ST_RT_LIVE };
enum { BGMT_WHEEL_LEFT=1, BGMT_WHEEL_RIGHT, BGMT_WHEEL_UP, BGMT_WHEEL_DOWN,
       GMT_OLC_INFO_CHANGED, BGMT_TOUCH_1_FINGER, BGMT_TOUCH_2_FINGER,
       BGMT_UNTOUCH_1_FINGER, BGMT_UNTOUCH_2_FINGER, BGMT_PRESS_HALFSHUTTER,
       BGMT_TRASH, BGMT_MENU, BGMT_PLAY, BGMT_Q, BGMT_LV, BGMT_INFO,
       BGMT_PRESS_ZOOM_IN, BGMT_PRESS_ZOOM_OUT };

static _Alignas(0x100000) uint8_t lcd[0x100000];
static _Alignas(64) uint8_t canvas[720*480*2+63];
static uint8_t *page=lcd+0x100;
static uint8_t *other(void) { return (uint8_t *)((uintptr_t)page ^ 0x80000u); }
static int lv,LV_PAUSED,EXT_MONITOR_CONNECTED,dofpreview,icu_uilock,sensor_cleaning;
static struct { int job_state; } lens_info;
static int DISPLAY_IS_ON=1,studio_dashboard=1;
static volatile unsigned studio_rt_epoch,studio_rt_flips;
static unsigned now=20000;
static int held,notice,handoff,half,menu,renders,full_renders,posted,redraws;
static int can_draw=1,intact=1,force_same,locked;
static unsigned cli(void) { assert(!locked); return locked=1; }
static void sei(unsigned f) { assert(locked && f==1); locked=0; }
static unsigned get_ms_clock(void) { return now; }
static uint8_t *bmp_vram_raw(void) { return page; }
static uint8_t *bmp_vram_idle(void) { return force_same ? page : other(); }
static int studio_rt_can(int role) { return role==(lv?ST_RT_LIVE:ST_RT_DASH) && can_draw; }
static int studio_rt_commit(int role,unsigned epoch,unsigned flips,void *addr)
{
    return studio_rt_can(role) && epoch==studio_rt_epoch && flips==studio_rt_flips &&
        addr==page && held;
}
static uint8_t *studio_rt_alloc(int role,unsigned n,int flags)
{
    assert(role==ST_RT_DASH && n<=sizeof(canvas) && flags==(MEM_LAB_PIN|MEM_DMA));
    return canvas;
}
static void studio_rt_free(void *p) { (void)p; assert(0); }
static int GetFreeMemForMalloc(void) { return 0; }
static int GetFreeMemForAllocateMemory(void) { return 0; }
static int get_halfshutter_pressed(void) { return half; }
static int get_global_draw(void) { return 1; }
static int display_idle(void) { return !menu; }
static int studio_menu_handoff(void) { return handoff; }
static int studio_notice_active(void) { return notice; }
static int studio_film_powering_off(void) { return 0; }
static int gui_menu_shown(void) { return menu; }
static int studio_front_held(void) { return held; }
static int studio_front_take(void) { return held=1; }
static int studio_front_adopt(void) { assert(handoff); return held=1; }
static int studio_front_repair(void) { return held=1; }
static int studio_front_drop(void) { int old=held; held=0; return old; }
static int canon_gui_front_buffer_disabled(void) { return held; }
static void redraw(void) { redraws++; }
static void shoot_task_redraw(void) { posted++; }
static int studio_popup_active(void) { return 0; }
static void pop_tick(void) { assert(0); }

enum fault { CLEAN, ABA, OWNER, PAGE, NOTICE, LV, CABLE, DROP };
static enum fault inject;
static unsigned copy_rows, trigger;
static void *copy_row(void *dest,const void *source,size_t n)
{
    uintptr_t offset=(uintptr_t)dest-(uintptr_t)lcd;
    assert(n<=720 && offset<sizeof(lcd));
    offset=(offset&0x7ffff)-0x100;
    assert(offset/BMPPITCH<480 && offset%BMPPITCH+n<=720);
    memcpy(dest,source,n);
    if (++copy_rows==trigger)
    {
        switch (inject)
        {
            case ABA: studio_rt_flips+=2; break;
            case OWNER: studio_rt_epoch++; break;
            case PAGE: page=other(); break;
            case NOTICE: notice=1; break;
            case LV: lv=1; break;
            case CABLE: EXT_MONITOR_CONNECTED=1; break;
            case DROP: held=0; break;
            default: break;
        }
    }
    return dest;
}
#define memcpy copy_row
#include "controls.inc"
#undef memcpy

static struct dash_data values={.theme=PANEL_IRIS, .av=35, .iso=100};
static uint8_t *target;
static int refresh_during_sentinel;
void studio_bmp_target(uint8_t *p) { target=p; }
static struct dash_data panel_read(void) { return values; }
static int panel_intact(int theme)
{
    assert(!locked && theme==values.theme);
    if (refresh_during_sentinel) dash_refresh=1;
    return intact;
}
static void bmp_fill(int color,int x,int y,int w,int h)
{
    assert(target && target!=page);
    for (int i=0;i<h;i++) memset(target+(y+i)*BMPPITCH+x,color,w);
}
static void panel_render(struct dash_data *d,unsigned mask,int full)
{
    renders++;
    if (full)
    {
        ++full_renders;
        bmp_fill(12+d->theme,0,0,720,480);
    }
    else assert(mask==2);
    const struct panel_region *box=&panel_cells[d->theme-1][1];
    bmp_fill(d->av,box->x,box->y,box->w,box->h);
}
static void dash_render(struct dash_data *d)
{
    renders++;
    ++full_renders;
    bmp_fill(d->av,0,0,720,480);
}
static void dash_exposure(struct dash_data *d,unsigned mask)
{ (void)d; (void)mask; assert(0); }
static void dash_scale(int ae) { (void)ae; assert(0); }
#include "present.inc"

static void same(uint8_t *front)
{
    assert(dash_canvas && dash_committed && !target);
    for (int y=0;y<480;y++)
    {
        unsigned pos=BMPPITCH*y;
        assert(!memcmp(front+pos,dash_canvas+pos,720));
        for (int x=720;x<BMPPITCH;x++) assert(front[pos+x]==0x5a);
    }
}
static void tear(int x,int y,int w,int h)
{
    for (int i=0;i<h;i++) memset(page+(i+y)*BMPPITCH+x,0xf4,w);
}
static void isolated(int x,int y)
{
    unsigned before=studio_paint_repairs;
    tear(x,y,1,1);
    for (int i=0;i<8;i++) assert(dash_present(0));
    same(page);
    assert(studio_paint_repairs==before+1 && studio_paint_px<=240);
}
static void damage(int theme)
{
    values.theme=theme;
    assert(dash_present(0));
    same(page);
    unsigned copies=copy_rows;
    int painted=renders;
    for (int i=0;i<12;i++) assert(dash_present(0));
    assert(copies==copy_rows && painted==renders);
    isolated(0,0); isolated(719,479); isolated(371,417);
    for (int i=0;i<8;i++)
    {
        tear(457,118,96,37);
        assert(dash_present(0));
        same(page);
        assert(studio_paint_px<=112*47);
    }
    assert(renders==painted);
    tear(0,0,720,480);
    assert(dash_present(0) && studio_paint_px==720*480 && renders==painted);
    same(page);
    refresh_during_sentinel=1;
    assert(dash_present(0) && dash_refresh);
    refresh_during_sentinel=0;
    assert(dash_present(0) && studio_paint_px==720*480 && renders==painted);
    intact=0;
    assert(dash_present(0) && studio_paint_px==720*480 && renders==painted);
    intact=1;
    studio_rt_flips++;
    studio_dashboard_before_flip();
    page=other();
    assert(dash_present(0) && studio_paint_px==720*480 && renders==painted);
    same(page);
    tear(3,401,90,16);
    ++values.av;
    int old=full_renders;
    assert(dash_present(0));
    assert(full_renders==old+(theme==PANEL_CLASSIC));
    same(page);
}
static void interrupted(enum fault fault, unsigned at)
{
    values.av++;
    copy_rows=0;
    trigger=at;
    inject=fault;
    assert(!dash_present(0) && !dash_committed);
    assert(copy_rows>=at && copy_rows<=at+7);
    trigger=0; inject=CLEAN; notice=lv=EXT_MONITOR_CONNECTED=0;
    int old=full_renders;
    assert(dash_present(0) && full_renders==old+1);
    same(page);
}

static int allow_trim;
void studio_trim_graphics(void) { if (allow_trim) studio_art_release(); }
/* No resets inside each run. A deferred event or stale front-buffer lease
 * from a previous cycle must not leak into the next cycle. */
static void repeat_handoffs(int theme)
{
    values.theme=theme;
    assert(dash_present(0));
    for (unsigned n=0;n<100;n++)
    {
        now+=37;
        assert(studio_dashboard_event(n&1 ? BGMT_WHEEL_LEFT : BGMT_WHEEL_RIGHT));
        values.av=29+n%43;
        assert(dash_present(0));
        studio_rt_flips++;
        studio_dashboard_before_flip();
        page=other();
        assert(dash_present(0));
        same(page);
        notice=1;
        tear(180,108,335,42);
        unsigned copies=copy_rows;
        assert(dash_tick() && copy_rows==copies);
        notice=0;
        assert(dash_tick());
        same(page);
        assert(!studio_dashboard_event(BGMT_TOUCH_1_FINGER));
        assert(!held && !dash_committed);
        assert(!studio_dashboard_event(BGMT_UNTOUCH_1_FINGER));
        half=1;
        assert(studio_dashboard_event(BGMT_PRESS_HALFSHUTTER));
        assert(dash_present(0));
        half=0;
        assert(studio_dashboard_event(BGMT_TRASH));
        held=0; handoff=1;
        assert(studio_dashboard_resume());
        handoff=0;
        same(page);
        assert(studio_dashboard_event(BGMT_PLAY));
        assert(!held && !dash_committed);
        menu=1; now+=410;
        assert(!dash_present(0));
        menu=0;
        assert(dash_present(0));
        assert(studio_dashboard_event(BGMT_LV));
        lv=1;
        uint8_t *scratch=studio_lv_take();
        assert(scratch && !dash_committed && !dash_canvas && !held);
        memset(scratch,0xe1,720*480*2);
        studio_lv_release(scratch);
        lv=0; now+=500;
        assert(dash_tick());
        now+=200;
        assert(dash_tick());
        same(page);
    }
}
int main(void)
{
    memset(lcd,0x5a,sizeof(lcd));
    studio_lv_reserve();
    assert(!studio_art_take(720*480*2-BMP_VRAM_SIZE+1));
    assert(studio_art_take(171828)==canvas+BMP_VRAM_SIZE);
    assert(!studio_art_take(32));
    assert(!studio_lv_take());
    studio_art_release();
    for (int t=0;t<4;t++) damage(t);
    printf("PASS classic/A/C/E: %u bounded repairs, %u canvas reuses\n",
           studio_paint_repairs,studio_paint_reuses);
    values.theme=PANEL_IRIS;
    assert(dash_present(0));
    for (int f=ABA;f<=DROP;f++)
    {
        interrupted(f,1);
        interrupted(f,8);
        interrupted(f,260);
    }
    assert(!dash_copy(-1,0,8,8) && !dash_copy(0,-1,8,8) &&
           !dash_copy(719,478,2,1) && !dash_copy(719,479,1,2) &&
           !dash_copy(0,0,0,1) && !dash_copy(0,0,1,0));
    assert(!dash_copy(INT32_MAX,0,123,0) && !dash_copy(0,0,INT32_MAX,INT32_MAX));
    printf("PASS intraframe epoch/ABA, native notice, ownership, cable, page and LV, 21 interruptions\n");

    now=UINT32_MAX-70;
    assert(studio_dashboard_event(BGMT_WHEEL_LEFT));
    now=62; /* wraps in the 160 ms dial window */
    studio_rt_flips++;
    copy_rows=0; studio_dashboard_before_flip();
    assert(copy_rows==480);
    same(other());
    page=other(); assert(dash_present(0));
    ++studio_rt_flips; trigger=8; inject=OWNER; copy_rows=0;
    studio_dashboard_before_flip();
    assert(copy_rows==16);
    trigger=0; inject=CLEAN;
    page=other(); assert(dash_present(0)); same(page);
    ++studio_rt_flips; copy_rows=0;
    studio_dashboard_before_flip(); assert(!copy_rows);
    assert(studio_dashboard_event(BGMT_WHEEL_UP)); now+=161;
    studio_dashboard_before_flip(); assert(!copy_rows);
    assert(!studio_dashboard_event(BGMT_TOUCH_1_FINGER));
    assert(!held && !dash_committed && redraws);
    assert(!studio_dashboard_event(BGMT_UNTOUCH_1_FINGER));
    assert(!dash_present(0));
    half=1; assert(studio_dashboard_event(BGMT_PRESS_HALFSHUTTER));
    assert(dash_present(0)); same(page);
    half=0; handoff=1; held=0;
    assert(studio_dashboard_resume()); handoff=0;
    same(page);
    lv=1; uint8_t *loan=studio_lv_take();
    assert(loan && !dash_canvas && !dash_committed);
    memset(loan,0xe1,sizeof(canvas));
    studio_lv_release(loan); lv=0;
    assert(dash_tick()); same(page);
    printf("PASS dial carry, timeout across clock wrap, tap/half-press/menu and LV handoff\n");
    for (int theme=PANEL_IRIS;theme<=PANEL_RIDGE;theme++) repeat_handoffs(theme);
    puts("PASS 3 x 100 dashboard cycles: dial, flip, notice, tap, half, ML, PLAY, LV, release");

    slv_canvas=NULL; dash_canvas=NULL; dash_committed=0;
    force_same=1;
    assert(!dash_present(0));
    force_same=0;
    assert(dash_present(0));
    int prior=full_renders;
    studio_rt_flips++; studio_dashboard_before_flip(); page=other();
    assert(dash_present(0) && full_renders==prior+1);
    page++; assert(!dash_present(0)); page--;
    puts("PASS no-private-canvas fallback, source alias and invalid LCD rejection");
    return 0;
}
