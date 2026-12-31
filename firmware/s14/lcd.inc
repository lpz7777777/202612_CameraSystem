/* SPDX-License-Identifier: GPL-2.0-or-later
 * Shared LCD geometry. Only film_play can write display buffers.
 * Canon owns the capture review completely. */
enum { QR_WORDS=720*480/2 };
static inline int qr_clip(int x)
{
    return x < 0 ? 0 : x > 255 ? 255 : x;
}

static uintptr_t qr_page(void)
{
    /* Platform macro is a non-volatile lvalue updated by the display task. */
    return *(volatile __typeof__(YUV422_LV_BUFFER_DISPLAY_ADDR) *)&YUV422_LV_BUFFER_DISPLAY_ADDR;
}

static uint32_t qr_digest(const volatile uint32_t *p)
{
    uint32_t h = 2166136261u;
    for (int i = 0; i < QR_WORDS; ++i) h = (h ^ p[i]) * 16777619u;
    return h;
}

enum { PVIEW_MAX=32, PVIEW_W=648, PVIEW_H=432, PVIEW_X=36, PVIEW_Y=24 };
/* Two independent luma values and averaged signed Rec.709 chroma. */
static void pview_line(uint32_t *to,const uint8_t *row,unsigned width)
{
    unsigned step=width*65536u/PVIEW_W, phase=step/2;
    for (int x=0;x<PVIEW_W;x+=2)
    {
        const uint8_t *a=row+3*(phase>>16); phase+=step;
        const uint8_t *b=row+3*(phase>>16); phase+=step;
        int r=a[0]+b[0],g=a[1]+b[1],bl=a[2]+b[2];
        unsigned y0=(218*a[0]+732*a[1]+74*a[2]+512)>>10;
        unsigned y1=(218*b[0]+732*b[1]+74*b[2]+512)>>10;
        unsigned u=(uint8_t)(qr_clip(((-117*r-395*g+512*bl+1024)>>11)+128)-128);
        unsigned v=(uint8_t)(qr_clip(((512*r-465*g-47*bl+1024)>>11)+128)-128);
        *to++=u | (y0<<8) | (v<<16) | (y1<<24);
    }
}

