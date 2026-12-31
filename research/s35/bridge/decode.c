/* SPDX-License-Identifier: GPL-2.0-or-later
 * IJG software planar oracle. Only local reference 5184x3456 images. */
#include <stdio.h>
#include <stdint.h>
#include <assert.h>
#include "jpeglib.h"
extern void s35_setup(void);
extern void s35_fast_unpack(const unsigned char *,unsigned char *,unsigned);
enum { W=5184,H=3456 };
static unsigned char y[8][W],u[8][W/2],v[8][W/2],pairs[2*W],rgb[3*W];
int main(int argc,char **argv)
{
    assert(argc==4);
    s35_setup();
    FILE *packed=fopen(argv[3],"wb"); assert(packed);
    FILE *in=fopen(argv[1],"rb"),*out=fopen(argv[2],"wb");
    assert(in && out);
    struct jpeg_decompress_struct dec={0};
    struct jpeg_error_mgr err;
    dec.err=jpeg_std_error(&err);
    jpeg_create_decompress(&dec);jpeg_stdio_src(&dec,in);
    assert(jpeg_read_header(&dec,TRUE)==JPEG_HEADER_OK && dec.image_width==W && dec.image_height==H);
    assert(dec.num_components==3 && !dec.progressive_mode && dec.jpeg_color_space==JCS_YCbCr);
    for(int i=0;i<3;i++)assert(dec.comp_info[i].h_samp_factor==(i?1:2) && dec.comp_info[i].v_samp_factor==1);
    dec.raw_data_out=TRUE;dec.do_fancy_upsampling=FALSE;dec.dct_method=JDCT_ISLOW;
    assert(jpeg_start_decompress(&dec));
    JSAMPROW rows[3][8];JSAMPARRAY buf[3]={rows[0],rows[1],rows[2]};
    for(int i=0;i<8;i++){rows[0][i]=y[i];rows[1][i]=u[i];rows[2][i]=v[i];}
    for(int row=0;row<H;row+=8) {
        assert(jpeg_read_raw_data(&dec,buf,8)==8);
        for(int i=0;i<8;i++) {
            for(int x=0;x<W;x+=2) {
                pairs[2*x]=u[i][x/2]^128;pairs[2*x+1]=y[i][x];
                pairs[2*x+2]=v[i][x/2]^128;pairs[2*x+3]=y[i][x+1];
            }
            assert(fwrite(pairs,1,sizeof(pairs),packed)==sizeof(pairs));
            s35_fast_unpack(pairs,rgb,W);
            assert(fwrite(rgb,1,sizeof(rgb),out)==sizeof(rgb));
        }
    }
    assert(jpeg_finish_decompress(&dec));
    jpeg_destroy_decompress(&dec);
    assert(!fclose(in) && !fclose(out) && !fclose(packed));
    return 0;
}
