/* SPDX-License-Identifier: GPL-2.0-or-later
 * Studio Link, EOS 700D.115 only. Copy a slice of the *front* indexed
 * LCD plane into the caller's packet. No idle-page lookup, YUV, register
 * access, allocation, redraw, or wait. Discard the packet on failure.
 * The caller owns the USB grant and busy checks, including before send. */
#if BMPPITCH != 960
#error "Studio panel snapshots require the 700D internal BMP layout"
#endif
static int sl_panel_on(void)
{
    return DISPLAY_STATEOBJ && DISPLAY_IS_ON && !EXT_MONITOR_CONNECTED &&
           !ml_shutdown_requested && !lv && !LV_PAUSED;
}

static int sl_panel(unsigned char *data,unsigned off,unsigned n)
{
    if (!data || !n || n>16384u || off>=720u*480u || n>720u*480u-off ||
        !sl_panel_on()) return 0;

    unsigned epoch=studio_rt_epoch, flips=studio_rt_flips;
    const unsigned char *page=bmp_vram_raw();
    /* As in studio_rt_menu_copy, accept only the internal LCD crop. The
     * generic bmp_vram() may instead select the idle page or a painter. */
    if (((uintptr_t)page&0xfffu)!=0x100u ||
        (uintptr_t)page<BMP_HDMI_OFFSET ||
        (uintptr_t)page>~(uintptr_t)0-BMP_VRAM_SIZE) return 0;
    unsigned row=off/720u, x=off%720u;
    while (n)
    {
        unsigned take=n<720u-x?n:720u-x;
        memcpy(data,page+row*BMPPITCH+x,take);
        data+=take;
        n-=take;
        row++;
        x=0;
    }
    /* Detect page flips even when A -> B -> A happened within a packet.
     * Separate packets can be from separate frames; never freeze the UI. */
    return sl_panel_on() && page==bmp_vram_raw() &&
           epoch==studio_rt_epoch && flips==studio_rt_flips;
}

/* One complete packet, 256 little-endian 0xAAYYUUVV words. Only the
 * palette value field is exported. Skip the other two fields entirely.
 * The base palette omits transient ML changes made in display hardware. */
static int sl_panel_palette(unsigned char *data,unsigned off,unsigned n)
{
    /* A USB connection may darken the LCD. The fixed table is still
     * useful for an off-screen preview, even with no active front page. */
    if (!data || off || n!=1024u || ml_shutdown_requested) return 0;
    unsigned epoch=studio_rt_epoch, flips=studio_rt_flips;
    for (unsigned i=0;i<256;i++)
        memcpy(data+4*i,&LCD_Palette[3*i+2],4);
    return !ml_shutdown_requested && epoch==studio_rt_epoch && flips==studio_rt_flips;
}
