/* Host stubs for testing the actual 700D canvas ownership code. */
#define BMP_VRAM_SIZE (960*540)
#define BMP_HDMI_OFFSET (30*960+120)
static int locked,cacheable,live_allowed,lv,LV_PAUSED;
static int menu_shown,studio_menu_opening,studio_menu_returning,studio_preview;
static int studio_popup_active(void) { return 0; }
static void studio_trim_graphics(void) {}
static unsigned char *dash_canvas;
static unsigned dash_committed,dash_refresh;
static unsigned char canvas[720*480*2+1024];
enum { ST_RT_DASH=11,ST_RT_LIVE=12 };
static int studio_rt_can(int role) { CHECK(role==ST_RT_LIVE);return live_allowed; }
#define UNCACHEABLE(p) (cacheable?(p)+1:(p))
#define BMP_LOCK(cmd) {CHECK(!locked);locked=1;cmd;CHECK(locked);locked=0;}
#define studio_rt_alloc(r,n,f) (canvas+13)
#define studio_rt_free(p) CHECK(0)
#include "studio_lv_shared.inc"
#undef studio_rt_free
#undef studio_rt_alloc
static int studio_cr_tail_active(void) { return slv_art_lease==2; }
enum { NORMAL, SHORT_TAIL, BAD_TAIL, STOP_TAIL, MENU_TAIL, LIVE_TAIL, PAUSE_TAIL, VERIFY_TAIL,
       VERIFY_MENU, VERIFY_STOP, WRITE_TAIL, SLOW_TAIL, LOAN_CASES };
static int exercise,physical;
static unsigned lent_reads;
static int borrowed(const unsigned char *p,unsigned n)
{
    uintptr_t addr=(uintptr_t)p, start=(uintptr_t)slv_canvas;
    if (addr<(uintptr_t)canvas || addr>=(uintptr_t)(canvas+sizeof(canvas))) return 0;
    CHECK(studio_cr_tail_active() && !(addr&511u));
    CHECK(addr>=start+BMP_VRAM_SIZE+512 && addr+n<=start+720*480*2-512);
    return 1;
}
static void ui_tests(void)
{
    CHECK(!studio_cr_tail_take(65536));
    studio_lv_reserve();
    for (unsigned i=0;i<512;i++) {
        slv_canvas=canvas+i;
        dash_canvas=slv_canvas+BMP_HDMI_OFFSET;
        CHECK(!studio_cr_tail_take(0) && !studio_cr_tail_take(1));
        CHECK(!studio_cr_tail_take(172800));
        cacheable=1; CHECK(!studio_cr_tail_take(131072)); cacheable=0;
        lv=1; CHECK(!studio_cr_tail_take(131072)); lv=0;
        LV_PAUSED=1; CHECK(!studio_cr_tail_take(131072)); LV_PAUSED=0;
        live_allowed=1;
        int defer=-1;
        void *p=studio_lv_take(&defer);
        CHECK(!defer && p && !studio_cr_tail_take(131072) && !studio_art_take(64));
        studio_lv_release(p);
        CHECK(studio_art_take(1024) && !studio_cr_tail_take(65536));
        studio_cr_tail_release();
        CHECK(!studio_lv_take(&defer) && !defer && !studio_cr_tail_take(65536));
        studio_art_release();
        uint8_t *tail=studio_cr_tail_take(131072);
        CHECK(tail && borrowed(tail,131072));
        studio_art_release();
        CHECK(studio_cr_tail_active() && !studio_art_take(1) && !studio_lv_take(&defer));
        CHECK(!studio_cr_tail_take(65536));
        CHECK(dash_canvas==slv_canvas+BMP_HDMI_OFFSET);
        studio_cr_tail_release();
        CHECK(defer==1 && !studio_cr_tail_active() && studio_art_take(128));
        studio_art_release();
        live_allowed=0;
    }
    memset(canvas,0xad,sizeof(canvas));
    CHECK(!locked && !slv_art_lease);
}
static void guard_test(void)
{
    CHECK(!locked && !studio_cr_tail_active());
    for (unsigned char *p=canvas;p<slv_canvas+BMP_VRAM_SIZE+512;p++) CHECK(*p==0xad);
    for (unsigned char *p=slv_canvas+720*480*2-512;p<canvas+sizeof(canvas);p++) CHECK(*p==0xad);
}
