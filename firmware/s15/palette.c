/* SPDX-License-Identifier: GPL-2.0-or-later
 * Recovery display for the ordinary, indexed Magic Lantern bitmap.
 * The real Canon palette is sampled read-only. Never program display
 * registers, select a new YUV address, or touch an unknown image buffer. */
#include <stdint.h>
/* The lower 80 slots are shared between stills and menu. Add other
 * opaque slots only if the device has a meaningful palette. */
void pv_palette(uint8_t *lut,const uint32_t *lcd)
{
    int yuv[256];
    unsigned n=0;
    for (int i=1;i<256;i++) {
        uint32_t c=lcd[3*i+2];
        if (c>>24!=3) continue;
        yuv[n++]=(int)(((unsigned)i<<24)|(c&0xffffffu));
    }
    /* Simulated display and early palettes. Use only fixed ML colours. */
    if (n<24) {
        n=0;
        for (int i=0;i<42;i++) yuv[n++]=((38+i)<<24)|((i*255/41)<<16);
        yuv[n++]=0x0836e37f;yuv[n++]=0x07b69e8b;yuv[n++]=0x0b127ff4;
        yuv[n++]=0x0fed810c;yuv[n++]=0x1395ac43;yuv[n++]=0x05ca1d81;
        yuv[n++]=0x0e496275;yuv[n++]=0x099438cc;
    }
    /* Reserve the last KiB for the YUV value actually displayed by each
     * slot. Diffuse its quantization error to avoid grey low-chroma rows. */
    uint32_t *colors=(uint32_t *)(lut+4096);
    for (unsigned i=0;i<n;i++) colors[(unsigned)yuv[i]>>24]=(unsigned)yuv[i];
    for (unsigned k=0;k<4096;k++) {
        int y=(k>>8)*17,u=((int)(k&15)-8)*16,v=((int)((k>>4)&15)-8)*16;
        unsigned best=~0u,slot=2;
        for (unsigned i=0;i<n;i++) {
            unsigned c=yuv[i];
            int a=y-(int)((c>>16)&255),b=u-(int8_t)(c>>8),d=v-(int8_t)c;
            unsigned cost=2*a*a+b*b+d*d;
            if (cost<best) {best=cost;slot=c>>24;}
        }
        lut[k]=slot;
    }
}
void pv_bitmap(uint8_t *dest,const uint32_t *row,const uint8_t *lut,unsigned line)
{
    const uint32_t *colors=(const uint32_t *)(lut+4096);
    int ey=0,eu=0,ev=0;
    /* Alternate scan direction. Every error is bounded before feedback.
     * Drive only the existing opaque overlay colours. */
    for (int i=0;i<648;i++) {
        unsigned x=(line&1)?647-i:i;
        uint32_t c=row[x>>1];
        int u=(int8_t)c+eu, v=(int8_t)(c>>16)+ev;
        int y=(int)((c>>(8+(x&1)*16))&255)+ey;
        int a=(u+136)>>4,b=(v+136)>>4;
        a=a<0?0:a>15?15:a;
        b=b<0?0:b>15?15:b;
        y=y<0?0:y>255?255:y;
        unsigned slot=lut[((y>>4)<<8)|(b<<4)|a];
        dest[x]=slot;
        unsigned q=colors[slot];
        ey=y-(int)((q>>16)&255);
        eu=u-(int8_t)(q>>8);
        ev=v-(int8_t)q;
        ey=ey< -48?-42:ey>48?42:ey-(ey>>3);
        eu=eu< -96?-84:eu>96?84:eu-(eu>>3);
        ev=ev< -96?-84:ev>96?84:ev-(ev>>3);
    }
}
