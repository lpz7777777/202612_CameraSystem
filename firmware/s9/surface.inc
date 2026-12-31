/* Studio S9, 700D.115. Included from dashboard.inc. GPL-2.0-or-later.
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
static volatile int dash_committed;
static volatile uint32_t dash_dial_time;
static volatile unsigned dash_dial_budget;

static void dash_prepare(void)
{
    static int tried;
    if (tried) return;
    tried = 1;
    /* No allocations during dial motion. Leave a reserve for modules;
     * skip the optional surface if the regular heaps are under pressure. */
    if (GetFreeMemForMalloc() < 4*BMP_VRAM_SIZE &&
        GetFreeMemForAllocateMemory() < 4*BMP_VRAM_SIZE) return;
    uint8_t *storage = malloc(BMP_VRAM_SIZE);
    if (storage) dash_canvas = storage + BMP_HDMI_OFFSET;
}

/* Accept exactly the internal LCD layout supported by the 700D port.
 * A stale external-monitor property must not misdirect a screen copy. */
static inline uint8_t *dash_lcd(void)
{
    uint8_t *p = bmp_vram_raw();
    return (((uintptr_t)p & 0xfff) == 0x100) ? p : 0;
}

static inline int dash_same_page(void)
{
    return dash_visible && studio_front_held() && dash_paint_id == dash_flips &&
           dash_lcd() == dash_output;
}

static int dash_copy(int x, int y, int w, int h)
{
    if (!dash_source || !dash_output) return 0;
    for (int row=y; row<y+h; row++)
    {
        if (!((row-y) & 7) && !dash_same_page()) return 0;
        int offset = row*BMPPITCH+x;
        memcpy(dash_output+offset, dash_source+offset, w);
    }
    return dash_same_page();
}

/* Scan one interlaced group each tick, not 345600 bytes each time.
 * A rectangular tear eight rows tall will be seen in any group. Even
 * a one-pixel error is checked within a complete eight-tick sweep.
 * A mismatch forces a clean composite; never "learn" from the LCD. */
static int dash_damaged(void)
{
    static unsigned phase;
    if (!dash_canvas) return 0;
    phase = (phase + 3) & 7;
    for (int y=phase; y<480; y+=8)
    {
        if (!dash_same_page()) return 1;
        const uint32_t *a = (const uint32_t *)(dash_output+y*BMPPITCH);
        const uint32_t *b = (const uint32_t *)(dash_canvas+y*BMPPITCH);
        for (int i=0; i<720/4; i+=4)
            if ((a[i]^b[i]) | (a[i+1]^b[i+1]) |
                (a[i+2]^b[i+2]) | (a[i+3]^b[i+3])) return 1;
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
    if (!dash_dial_budget || !dash_committed || !dash_canvas ||
        !studio_front_held() || studio_menu_handoff() || studio_notice_active() ||
        get_ms_clock() - dash_dial_time > 160U || !dash_ready()) return;
    uint8_t *front = dash_lcd();
    if (!front || front != dash_shown) return;
    dash_dial_budget--;
    uint8_t *next = (uint8_t *)((uintptr_t)front ^ 0x80000);
    for (int y=0; y<480; y++)
    {
        if (!(y & 15) && (!dash_visible || !dash_committed ||
            !studio_front_held() || dash_lcd()!=front)) return;
        memcpy(next+y*BMPPITCH, dash_canvas+y*BMPPITCH, 720);
    }
}
