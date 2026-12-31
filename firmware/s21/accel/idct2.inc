/* SPDX-License-Identifier: GPL-2.0-or-later
 * Exact specialization of the S15 ISLOW butterfly for a 2x2 corner.
 * Keep the two independent IJG roundings and range-limit lookup.
 */
static __attribute__((noinline)) void
s21_idct2(JCOEFPTR c,ISLOW_MULT_TYPE *q,JSAMPARRAY output,
          JDIMENSION col,JSAMPLE *limit)
{
    const int p=c[0]*q[0];
    if (!(c[1]|c[8]|c[9])) {
        unsigned v=limit[((p*4+PASS2_OFFSET)>>PASS2_BITS)&RANGE_MASK];
        v*=0x01010101u;
        for (int i=0;i<8;++i) {
            JSAMPROW row=output[i]+col;
            __builtin_memcpy(row,&v,4);
            __builtin_memcpy(row+4,&v,4);
        }
        return;
    }
    int work[16];
    for (int i=0;i<2;i++) {
        int dc=(i ? c[1]*q[1] : p)*8192+1024;
        int ac=c[i+8]*q[i+8];
#define COL(j,m) work[2*(j)+i]=(dc+(m)*ac)>>11; work[2*(7-(j))+i]=(dc-(m)*ac)>>11
        COL(0,11363); COL(1,9633); COL(2,6437); COL(3,2260);
#undef COL
    }
    for (int i=0;i<8;i++) {
        JSAMPROW row=output[i]+col;
        int dc=(work[2*i]+PASS2_OFFSET)*8192,ac=work[2*i+1];
#define ROW(j,m) row[j]=limit[((dc+(m)*ac)>>18)&RANGE_MASK]; row[7-(j)]=limit[((dc-(m)*ac)>>18)&RANGE_MASK]
        ROW(0,11363); ROW(1,9633); ROW(2,6437); ROW(3,2260);
#undef ROW
    }
}
