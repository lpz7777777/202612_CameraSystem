/* Studio S24, 700D.115. Included from dashboard.inc. GPL-2.0-or-later.
 * A and B in Canon's LCD pair can swap at any time. Neither is a safe
 * backing store. Render under BMP_LOCK into one stable, task-local target.
 * Only the presenter writes the visible page. Release immediately if the
 * original standby dialog, the LCD or our own front-buffer hold goes away. */
extern void studio_bmp_target(uint8_t *target);
static uint8_t *dash_canvas;
static uint8_t *dash_source;
static uint8_t *dash_output;
static uint8_t *dash_shown;
static volatile unsigned dash_flips;
static unsigned dash_paint_id, dash_shown_id;
static unsigned dash_paint_epoch, dash_paint_flips;
static volatile int dash_committed;
static volatile uint32_t dash_dial_time;
static volatile unsigned dash_dial_budget;
static volatile unsigned dash_dial_seq;
volatile unsigned studio_paint_full, studio_paint_part, studio_paint_ms, studio_paint_px;
volatile unsigned studio_paint_repairs, studio_paint_reuses;
volatile unsigned studio_dial_ms=~0u;
static unsigned dash_pixels;

#include "studio_lv_shared.inc"
static void dash_prepare(void)
{
    static int tried;
    if (tried || slv_canvas) return;
    tried = 1;
    /* No allocations during dial motion. Leave a reserve for modules;
     * skip the optional surface if the regular heaps are under pressure. */
    if (GetFreeMemForMalloc() < 4*BMP_VRAM_SIZE &&
        GetFreeMemForAllocateMemory() < 4*BMP_VRAM_SIZE) return;
    uint8_t *storage = studio_rt_alloc(ST_RT_DASH,BMP_VRAM_SIZE,MEM_LAB_PIN|MEM_DMA);
    if (storage) dash_canvas = storage + BMP_HDMI_OFFSET;
}

/* Accept exactly the internal LCD layout supported by the 700D port.
 * A stale external-monitor property must not misdirect a screen copy. */
static inline uint8_t *dash_lcd(void)
{
    uint8_t *p = bmp_vram_raw();
    return (((uintptr_t)p & 0xfff) == 0x100) ? p : 0;
}

/* The display task publishes a global flip counter even for transitions
 * which bypass studio_dashboard_before_flip (menu, Q, native takeover).
 * Neither an A -> B -> A cycle nor a role change can reuse our token. */
static inline int dash_frame_valid(void)
{
    return dash_paint_epoch == studio_rt_epoch && dash_paint_flips == studio_rt_flips &&
           dash_paint_id == dash_flips && dash_lcd() == dash_output;
}

static inline int dash_same_page(void)
{
    return dash_visible && !lv && !EXT_MONITOR_CONNECTED && !studio_notice_active() &&
           studio_front_held() && dash_frame_valid();
}

static int dash_copy(int x, int y, int w, int h)
{
    if (!dash_source || !dash_output || dash_source == dash_output ||
        (unsigned)x >= 720 || (unsigned)y >= 480 ||
        w <= 0 || h <= 0 || w > 720-x || h > 480-y) return 0;
    dash_pixels+=w*h;
    for (int row=y; row<y+h; row++)
    {
        if (!((row-y) & 7) && !dash_same_page()) return 0;
        int offset = row*BMPPITCH+x;
        memcpy(dash_output+offset, dash_source+offset, w);
    }
    return dash_same_page();
}

/* One interlaced group per tick. Expand a hit by seven rows on each
 * side so a rectangular tear >= 8 lines is repaired on the first scan,
 * including the unsampled edges. An isolated pixel still takes at most
 * eight eligible ticks. Copy only from the private committed canvas.
 * Large damage uses the normal full transfer. No extra shadow memory. */
struct dash_damage { int x,y,w,h; };
static int dash_find_damage(struct dash_damage *r)
{
    static unsigned phase;
    if (!dash_canvas) return 0;
    int left=720, right=0, top=480, bottom=0;
    phase = (phase + 3) & 7;
    for (int y=phase; y<480; y+=8)
    {
        if (!dash_same_page()) return 1;
        const uint32_t *a = (const uint32_t *)(dash_output+y*BMPPITCH);
        const uint32_t *b = (const uint32_t *)(dash_canvas+y*BMPPITCH);
        for (int i=0; i<720/4; i+=4)
            if ((a[i]^b[i]) | (a[i+1]^b[i+1]) |
                (a[i+2]^b[i+2]) | (a[i+3]^b[i+3]))
            {
                if (left > 4*i) left = 4*i;
                if (right < 4*i+16) right = 4*i+16;
                if (top > y) top = y;
                bottom = y;
            }
        if (right && (right-left)*(bottom-top+15) >= 720*240) return 1;
    }
    if (right)
    {
        r->x = left;
        r->y = top < 7 ? 0 : top-7;
        r->w = right-left;
        r->h = (bottom > 472 ? 480 : bottom+8)-r->y;
    }
    return 0;
}

/* Even if the Canon pointer cycles A -> B -> A in a single draw, the
 * display epoch invalidates that draw. For the first two status updates
 * during a dial turn only, carry a COMPLETE committed frame across the
 * flip. Never paint a pending warning, Q panel, native control, menu or LV.
 * Display callback: no memory allocation, GUI requests, sleeps or locks. */
void studio_dashboard_before_flip(void)
{
    if (!dash_visible) return;
    dash_flips++;
    unsigned flips=studio_rt_flips, epoch=studio_rt_epoch;
    if (!dash_dial_budget || !dash_committed || !dash_canvas ||
        !studio_front_held() || studio_menu_handoff() || studio_notice_active() ||
        get_ms_clock() - dash_dial_time > 160U || !dash_ready()) return;
    uint8_t *front = dash_lcd(), *source=dash_canvas;
    if (!source || !front || front != dash_shown || !dash_dial_budget) return;
    dash_dial_budget--;
    uint8_t *next = (uint8_t *)((uintptr_t)front ^ 0x80000);
    for (int y=0; y<480; y++)
    {
        if (!(y & 15) && (!dash_visible || !dash_committed || source!=dash_canvas ||
            epoch!=studio_rt_epoch || flips!=studio_rt_flips ||
            !studio_front_held() || dash_lcd()!=front || studio_menu_handoff() ||
            studio_notice_active())) return;
        memcpy(next+y*BMPPITCH, source+y*BMPPITCH, 720);
    }
}
