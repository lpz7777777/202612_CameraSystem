/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host only. Input is one verified local 4:2:2 JPEG. No actual camera buffer.
 * stdout is a private anonymous pipe to the simulator, never a saved image. */
#include <stdint.h>
#include <stdlib.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "jpeglib.h"

enum { W=5184,H=3456 };
static unsigned char src[24<<20],ref[2][128][3],pair[2][128][4],row[W*3];
static unsigned n;

static void image(unsigned scale, int reference)
{
    struct jpeg_decompress_struct d={0};
    struct jpeg_error_mgr err;
    d.err=jpeg_std_error(&err);
    jpeg_create_decompress(&d);
    jpeg_mem_src(&d,src,n);
    assert(jpeg_read_header(&d,TRUE)==JPEG_HEADER_OK);
    assert(d.image_width==W && d.image_height==H && d.jpeg_color_space==JCS_YCbCr &&
           d.num_components==3 && d.data_precision==8 && !d.progressive_mode);
    for(int i=0;i<3;i++)assert(d.comp_info[i].h_samp_factor==(i?1:2) && d.comp_info[i].v_samp_factor==1);
    d.do_fancy_upsampling=FALSE;
    d.dct_method=JDCT_ISLOW;
    d.out_color_space=reference ? JCS_RGB:JCS_YCbCr;
    d.scale_num=scale; d.scale_denom=8;
    assert(jpeg_start_decompress(&d));
    assert(d.output_width==W*scale/8 && d.output_height==H*scale/8 && d.output_components==3);
    unsigned count=0;
    for(unsigned y=0;y<d.output_height;y++){
        JSAMPROW p=row;
        assert(jpeg_read_scanlines(&d,&p,1)==1);
        for(unsigned j=0;j<16;j++){
            unsigned y0=(104+216*j)*scale/8;
            if(y!=y0 && !(reference && y==y0+1))continue;
            for(unsigned i=0;i<8;i++){
                unsigned x=(320+640*i)*scale/8,k=j*8+i;
                assert(!(x&1) && x+1<d.output_width);
                if(reference){
                    unsigned diff=y-y0;
                    memcpy(ref[diff][k],row+3*(x+diff),3);
                } else {
                    unsigned char *s=row+3*x,*out=pair[scale==3][k];
                    out[0]=(unsigned char)(s[1]-128);
                    out[1]=s[0];
                    out[2]=(unsigned char)(s[2]-128);
                    out[3]=s[3];
                }
                count++;
            }
        }
    }
    assert(count==(reference?256:128));
    assert(jpeg_finish_decompress(&d) && !err.num_warnings);
    jpeg_destroy_decompress(&d);
}

int main(void)
{
    if(isatty(0)||isatty(1))return 2;
    n=fread(src,1,sizeof(src),stdin);
    assert(n && n<sizeof(src));
    image(8,1);
    image(8,0);
    image(3,0);
    assert(fwrite(pair,sizeof(pair),1,stdout)==1);
    assert(fwrite(ref,sizeof(ref),1,stdout)==1);
    return 0;
}