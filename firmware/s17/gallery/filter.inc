/* SPDX-License-Identifier: GPL-2.0-or-later
 * The three overview scales each yield exactly 1296 x 864 for a 700D L
 * JPEG. Reduce 9 input samples to 5 without taking nearest neighbours.
 * Lanczos-2 at the reduced Nyquist frequency, quantized to Q6. The sum of
 * each phase is 64. Max absolute sum 76 => safe signed 16-bit row cache.
 * All channels share the same sample phase. 1:1 bypasses this filter. */
#define PV_O2 __attribute__((optimize("O2")))
enum { PV_RGB=720*3 };
struct pv_lines { int16_t ring[8][PV_RGB]; uint8_t rgb[PV_RGB]; };
static const int8_t pv_w[5][8]={
    {0,-3, 7,32,28, 3,-3,0},
    {0,-3,12,34,23, 0,-2,0},
    {-1,-2,17,36,17,-2,-1,0},
    {0,-2, 0,23,34,12,-3,0},
    {0,-3, 3,28,32, 7,-3,0}
};
static const int8_t pv_start[5]={-3,-1,1,2,4};
static PV_O2 void pv_horizontal(int16_t *dst,const uint8_t *rgb)
{
    for (int block=0;block<144;block++)
    {
        if (block && block<143)
        {
            /* Reuse 13 neighbouring samples per channel for all five
             * output phases. Keep the clamped reference at both edges. */
            for (int c=0;c<3;c++)
            {
                const uint8_t *p=rgb+block*27+c;
                dst[c]=32*p[0]+28*p[3]+7*p[-3]+3*(p[6]-p[-6]-p[9]);
                dst[c+3]=34*p[6]+23*p[9]+12*p[3]-3*p[0]-2*p[15];
                dst[c+6]=36*p[12]+17*(p[9]+p[15])-2*(p[6]+p[18])-p[3]-p[21];
                dst[c+9]=34*p[18]+23*p[15]+12*p[21]-3*p[24]-2*p[9];
                dst[c+12]=32*p[24]+28*p[21]+7*p[27]+3*(p[18]-p[15]-p[30]);
            }
            dst+=15;
            continue;
        }
        for (int phase=0;phase<5;phase++)
        {
            const int8_t *w=pv_w[phase];
            int n=9*block+pv_start[phase];
            int r=0,g=0,b=0;
            if (n>=0 && n+7<1296)
            {
                const uint8_t *s=rgb+3*n;
                for (int k=0;k<8;k++,s+=3)
                {
                    r+=w[k]*s[0]; g+=w[k]*s[1]; b+=w[k]*s[2];
                }
            }
            else for (int k=0;k<8;k++)
            {
                int j=n+k;
                const uint8_t *s=rgb+3*(j<0?0:j>1295?1295:j);
                r+=w[k]*s[0]; g+=w[k]*s[1]; b+=w[k]*s[2];
            }
            *dst++=r;*dst++=g;*dst++=b;
        }
    }
}
static PV_O2 void pv_vertical(struct pv_lines *f,int out)
{
    int n=(out/5)*9+pv_start[out%5];
    const int8_t *w=pv_w[out%5];
    const int16_t *rows[8];
    for (int k=0;k<8;k++)
    {
        int j=n+k;
        rows[k]=f->ring[(j<0?0:j>863?863:j)&7];
    }
    for (int i=0;i<PV_RGB;i++)
    {
        int v=w[0]*rows[0][i]+w[1]*rows[1][i]+w[2]*rows[2][i]+w[3]*rows[3][i]+
              w[4]*rows[4][i]+w[5]*rows[5][i]+w[6]*rows[6][i];
        v=(v+2048)>>12;
        f->rgb[i]=v<0?0:v>255?255:v;
    }
}
/* U and V use Canon's signed byte convention. Two independent luma
 * samples are preserved in each word, including exact 1:1 mode. */
static PV_O2 void pv_pack720(uint32_t *to,const uint8_t *p)
{
    for (int x=0;x<360;x++,p+=6)
    {
        int r=p[0]+p[3],g=p[1]+p[4],b=p[2]+p[5];
        unsigned y0=(218*p[0]+732*p[1]+74*p[2]+512)>>10;
        unsigned y1=(218*p[3]+732*p[4]+74*p[5]+512)>>10;
        int u=(-117*r-395*g+512*b+1024)>>11;
        int v=(512*r-465*g-47*b+1024)>>11;
        *to++=(uint8_t)(u>127?127:u) | y0<<8 | (uint8_t)(v>127?127:v)<<16 | y1<<24;
    }
}

