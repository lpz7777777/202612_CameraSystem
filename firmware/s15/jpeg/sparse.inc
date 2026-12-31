/* SPDX-License-Identifier: GPL-2.0-or-later
 * IJG ISLOW with the upper four inputs to each one-dimensional
 * transform equal to zero. Derived constants preserve every rounded
 * integer multiplier in IJG v10, including the 11363/11362 asymmetry.
 * The two passes have the same rounding and scaling as jpeg_idct_islow.
 */
static inline __attribute__((always_inline)) int s14_sparse(JCOEFPTR coeff)
{
    const unsigned *w=(const unsigned *)coeff;
    return !(w[2]|w[3]|w[6]|w[7]|w[10]|w[11]|w[14]|w[15]|
             w[16]|w[17]|w[18]|w[19]|w[20]|w[21]|w[22]|w[23]|
             w[24]|w[25]|w[26]|w[27]|w[28]|w[29]|w[30]|w[31]);
}
#define S14_TRANSFORM(x0,x1,x2,x3,offset) \
    INT32 dc=((x0)*8192)+(offset), even2=(x2)*10703, even3=(x2)*4433; \
    INT32 e0=dc+even2,e3=dc-even2,e1=dc+even3,e2=dc-even3; \
    INT32 o0=(x1)*11363+(x3)*9633, o1=(x1)*9633-(x3)*2259; \
    INT32 o2=(x1)*6437-(x3)*11362, o3=(x1)*2260-(x3)*6436
static __attribute__((noinline)) void
s14_idct4(JCOEFPTR c, ISLOW_MULT_TYPE *q, JSAMPARRAY output,
          JDIMENSION col, JSAMPLE *limit)
{
    int work[32];
    for (int i=0; i<4; ++i, ++c, ++q)
    {
        int a=c[0]*q[0], b=c[8]*q[8], d=c[16]*q[16], f=c[24]*q[24];
        S14_TRANSFORM(a,b,d,f,1024);
        int *p=work+i;
        p[0]=(e0+o0)>>11; p[28]=(e0-o0)>>11;
        p[4]=(e1+o1)>>11; p[24]=(e1-o1)>>11;
        p[8]=(e2+o2)>>11; p[20]=(e2-o2)>>11;
        p[12]=(e3+o3)>>11; p[16]=(e3-o3)>>11;
    }
    for (int i=0; i<8; ++i)
    {
        int *p=work+4*i;
        S14_TRANSFORM(p[0]+PASS2_OFFSET,p[1],p[2],p[3],0);
        JSAMPROW out=output[i]+col;
#define S14_SAMPLE(x) limit[((x)>>18)&RANGE_MASK]
        out[0]=S14_SAMPLE(e0+o0); out[7]=S14_SAMPLE(e0-o0);
        out[1]=S14_SAMPLE(e1+o1); out[6]=S14_SAMPLE(e1-o1);
        out[2]=S14_SAMPLE(e2+o2); out[5]=S14_SAMPLE(e2-o2);
        out[3]=S14_SAMPLE(e3+o3); out[4]=S14_SAMPLE(e3-o3);
#undef S14_SAMPLE
    }
}
#undef S14_TRANSFORM
