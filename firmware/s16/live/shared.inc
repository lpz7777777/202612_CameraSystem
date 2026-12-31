/* SPDX-License-Identifier: GPL-2.0-or-later
 * Reserve a single canvas before the font and artwork allocations split
 * the regular heap. All roles use the same DMA alias. In flight UI frames
 * retain the lock until the last copy. Only the owner may access pixels. */
static uint8_t *slv_canvas;
void studio_lv_reserve(void)
{
    slv_canvas=studio_rt_alloc(ST_RT_DASH,720*480*2+63,MEM_LAB_PIN|MEM_DMA);
    if (slv_canvas) dash_canvas=slv_canvas+BMP_HDMI_OFFSET;
}
static void *studio_canvas_take(int role)
{
    uint8_t *p=0;
    if (slv_canvas)
    {
        BMP_LOCK(
            if (studio_rt_can(role) && dash_canvas==slv_canvas+BMP_HDMI_OFFSET)
            {
                dash_committed=0;
                dash_canvas=0;
                dash_refresh=1;
                p=slv_canvas;
            }
        )
    }
    return p;
}
void *studio_lv_take(void) {return studio_canvas_take(ST_RT_LIVE);}
void *studio_view_take(void) {return studio_canvas_take(ST_RT_VIEW);}
void studio_lv_release(void *p)
{
    if (p!=slv_canvas) {studio_rt_free(p);return;}
    BMP_LOCK(
        dash_committed=0;
        dash_refresh=1;
        dash_canvas=slv_canvas+BMP_HDMI_OFFSET;
    )
}
