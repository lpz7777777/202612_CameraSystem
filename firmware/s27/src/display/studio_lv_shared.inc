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
/* On 700D the dashboard uses only BMP_VRAM_SIZE of the YUV canvas.
 * The menu may keep its compressed tiles in the unused tail until LV
 * requests the entire allocation. Never alias LCD/Canon memory. */
static volatile int slv_art_lease;
void *studio_art_take(unsigned bytes)
{
    uint8_t *tail=0;
    if (bytes > 720*480*2-BMP_VRAM_SIZE) return 0;
    BMP_LOCK(
        if (!slv_art_lease && slv_canvas && dash_canvas==slv_canvas+BMP_HDMI_OFFSET)
        {
            slv_art_lease=1;
            tail=slv_canvas+BMP_VRAM_SIZE;
        }
    )
    return tail;
}
void studio_art_release(void)
{
    BMP_LOCK( slv_art_lease=0; )
}
static void *studio_canvas_take(int role)
{
    uint8_t *p=0;
    if (slv_canvas)
    {
        BMP_LOCK(
            if (!slv_art_lease && studio_rt_can(role) && dash_canvas==slv_canvas+BMP_HDMI_OFFSET)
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
void *studio_lv_take(void)
{
    extern void studio_trim_graphics(void);
    if (slv_art_lease) studio_trim_graphics();
    return studio_canvas_take(ST_RT_LIVE);
}
void studio_lv_release(void *p)
{
    if (p!=slv_canvas) {studio_rt_free(p);return;}
    BMP_LOCK(
        dash_committed=0;
        dash_refresh=1;
        dash_canvas=slv_canvas+BMP_HDMI_OFFSET;
    )
}
