/* SPDX-License-Identifier: GPL-2.0-or-later
 * Experiment only. Input pairs: signed U, unsigned Y0, signed V, unsigned Y1.
 * Match IJG 10 non-fancy h2v1 integer RGB conversion. Width must be even. */
static inline unsigned char sat(int a)
{
    return (unsigned)a<256u ? a : a<0 ? 0 : 255;
}
void s35_unpack(const unsigned char *p,unsigned char *dst,unsigned width)
{
    if (!p || !dst || width<2 || (width&1) || width>5184) return;
    for(;width; width-=2, p+=4, dst+=6) {
        int cb=(p[0]^128)-128, cr=(p[2]^128)-128;
        int r=(91881*cr+32768)>>16;
        int g=(32768-22553*cb-46802*cr)>>16;
        int b=(116130*cb+32768)>>16;
        int a=p[1],d=p[3];
        dst[0]=sat(a+r); dst[1]=sat(a+g); dst[2]=sat(a+b);
        dst[3]=sat(d+r); dst[4]=sat(d+g); dst[5]=sat(d+b);
    }
}
