/* SPDX-License-Identifier: GPL-2.0-or-later
 * 700D only. slv_canvas is ML's own permanently pinned DMA allocation.
 * slv_art_lease: 0 idle, 1 RLE artwork, 2 CR2 read-ahead.
 * A complete LV frame owns the allocation by clearing dash_canvas first.
 * Only owner transitions are under BMP_LOCK, never a file operation. */
#if BMP_VRAM_SIZE != (960*540)
#error Unexpected 700D private bitmap extent
#endif
void *studio_cr_tail_take(unsigned bytes)
{
    unsigned char *out=0;
    /* Keep one sector of slack at each edge. The first sector includes
     * up to 511 bytes for alignment, outside the entire private BMP. */
    if (!bytes || (bytes&511u) || bytes>720u*480*2-BMP_VRAM_SIZE-1536u)
        return 0;
    BMP_LOCK(
        if (!slv_art_lease && slv_canvas && !lv && !LV_PAUSED &&
            dash_canvas==slv_canvas+BMP_HDMI_OFFSET &&
            slv_canvas==UNCACHEABLE(slv_canvas))
        {
            unsigned char *p=slv_canvas+BMP_VRAM_SIZE+512;
            p+=(-(uintptr_t)p)&511u;
            slv_art_lease=2;
            out=p;
        }
    )
    return out;
}

void studio_cr_tail_release(void)
{
    BMP_LOCK( if (slv_art_lease==2) slv_art_lease=0; )
}
