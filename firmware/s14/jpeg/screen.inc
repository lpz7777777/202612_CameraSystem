/* SPDX-License-Identifier: GPL-2.0-or-later
 * Build an exact scaled decoder row from the quantized encoder blocks.
 * For 4:2:2 the 1/8 decoder reads one coefficient from each luma block
 * and two coefficients from each chroma block (jpeg_idct_1x1, 2x1).
 * This is valid only with ordinary 8-bit YCbCr and full 16x8 MCUs.
 */
static inline unsigned s14_clip(int x)
{
    return x<0 ? 0 : x>255 ? 255 : (unsigned)x;
}

static inline void s14_pixel(unsigned char *out, int yy, int uu, int vv)
{
    int y=s14_clip(((yy+4)>>3)+128);
    int u=(int)s14_clip(((uu+4)>>3)+128)-128;
    int v=(int)s14_clip(((vv+4)>>3)+128)-128;
    out[0]=s14_clip(y+((91881*v+32768)>>16));
    out[1]=s14_clip(y+((-22553*u-46802*v+32768)>>16));
    out[2]=s14_clip(y+((116130*u+32768)>>16));
}

__attribute__((optimize("O2")))
int s14_screen_row(j_compress_ptr cinfo, unsigned char *out)
{
    my_coef_ptr coef=(my_coef_ptr)cinfo->coef;
    if (!coef || !coef->screen || coef->iMCU_row_num*8 != cinfo->next_scanline)
        return 0;
    const JCOEF *in=coef->screen;
    int y=cinfo->quant_tbl_ptrs[0]->quantval[0];
    int dc=cinfo->quant_tbl_ptrs[1]->quantval[0];
    int ac=cinfo->quant_tbl_ptrs[1]->quantval[1];
    for (unsigned i=0; i<324; ++i, in+=6, out+=6)
    {
        int u=in[2]*dc, v=in[4]*dc;
        int du=in[3]*ac, dv=in[5]*ac;
        s14_pixel(out,   in[0]*y, u+du, v+dv);
        s14_pixel(out+3, in[1]*y, u-du, v-dv);
    }
    return 1;
}
