/* SPDX-License-Identifier: GPL-2.0-or-later
 * One RGB888 scanline, Studio/IJG 10 4:2:2 arithmetic. Width in pixels.
 * U and V are the two's-complement byte encoding of centered chroma.
 * Each chroma input is rounded before the alternating-bias average.
 */
void s35_pack(const unsigned char *rgb, unsigned char *uyvy, unsigned width)
{
    if (!rgb || !uyvy || width>5184 || (width & 1u)) return;
    unsigned bias=0;
    while (width) {
        int g=rgb[1],r=rgb[0]-g,b=rgb[2]-g;
        int y0=(65536*g+19595*r+7471*b+32768)>>16;
        int u0=(8421375+32768*b-11058*r)>>16;
        int v0=(8421375+32768*r-5329*b)>>16;
        g=rgb[4];r=rgb[3]-g;b=rgb[5]-g;
        int y1=(65536*g+19595*r+7471*b+32768)>>16;
        int u1=(8421375+32768*b-11058*r)>>16;
        int v1=(8421375+32768*r-5329*b)>>16;
        uyvy[0]=(unsigned char)(((u0+u1+bias)>>1)^128u);
        uyvy[1]=(unsigned char)y0;
        uyvy[2]=(unsigned char)(((v0+v1+bias)>>1)^128u);
        uyvy[3]=(unsigned char)y1;
        bias^=1u;
        rgb+=6; uyvy+=4; width-=2;
    }
}
