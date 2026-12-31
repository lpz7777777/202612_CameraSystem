/* SPDX-License-Identifier: GPL-2.0-or-later
 * Only the 700D upright internal 720 x 480 LCD. On this model and only
 * for 0x100 crop, the visible pointer is page and the other bank differs
 * by bit 19 (src/bmp.c). Do not query bmp_vram_real()/idle() separately:
 * a display-mode change between samples can mix banks or assert on a
 * transient non-LCD pointer. */
static int studio_rt_menu_copy(unsigned epoch,unsigned flips,const void *page)
{
    if (!page || ((uintptr_t)page&0xfffu)!=0x100u) return 0;
    uint8_t *dst=(uint8_t *)page;
    const uint8_t *src=(const uint8_t *)((uintptr_t)page^0x80000u);
    for (int y=0;y<480;y+=8)
    {
        if (menu_redraw_cancel || !studio_rt_commit(ST_RT_MENU,epoch,flips,page))
            return 0;
        for (int i=0;i<8;i++,dst+=BMPPITCH,src+=BMPPITCH)
            memcpy(dst,src,720);
    }
    return studio_rt_commit(ST_RT_MENU,epoch,flips,page);
}
