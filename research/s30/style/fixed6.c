/* SPDX-License-Identifier: GPL-2.0-or-later
 * ARMv5TE proof of concept for non-mono, zero-halation tiles ONLY.
 * As in the production color mapper, RGBx input, RGB output and Q8 detail
 * already containing +128. Benchmark sets detail to rounding bias alone.
 */
#include <stdint.h>
int raise(int code) { __builtin_trap(); }

void fixed6(const int16_t (*table)[3], const uint8_t *src, uint8_t *dst,
            const int32_t *detail, int n)
{
    while (n--) {
        int r=src[0],g=src[1],b=src[2];
        src+=4;
        int y=(3483*r + 11718*g + 1183*b + 8192)>>14;
        int hi=r>g?0:1, lo=hi^1;
        int max=r>g?r:g, min=r>g?g:r;
        if (b>max) {max=b;hi=2;}
        if (b<min) {min=b;lo=2;}
        int mid=r+g+b-min-max;
        int a=max-mid, c=mid-min;
        const int16_t *base=table[y], *u=table[256+hi], *v=table[259+lo];
        int d=(*detail++) * 64;
#pragma GCC unroll 3
        for (int k=0;k<3;k++) {
            int t=(base[k]*255 + u[k]*a + v[k]*c + d)>>14;
            *dst++= t<0?0:t>255?255:t;
        }
    }
}
