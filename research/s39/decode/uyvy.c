/* SPDX-License-Identifier: GPL-2.0-or-later
 * Local 700D.115 test photos only. No upsampling or conversion to RGB. */
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include "jpeglib.h"
int main(int argc,char **argv) {
    struct jpeg_decompress_struct c={0};
    struct jpeg_error_mgr err;
    c.err=jpeg_std_error(&err); jpeg_create_decompress(&c);
    jpeg_stdio_src(&c,stdin);
    assert(jpeg_read_header(&c,TRUE)==JPEG_HEADER_OK);
    assert(c.image_width==5184 && c.num_components==3);
    c.raw_data_out=TRUE;c.do_fancy_upsampling=FALSE;
    c.dct_method=JDCT_ISLOW;
    assert(jpeg_start_decompress(&c));
    const unsigned n=argc==2?atoi(argv[1]):c.output_height;
    assert(n && !(n%8) && n<=c.output_height && c.max_h_samp_factor==2 && c.max_v_samp_factor==1);
    unsigned char p[8*5184*2],q[8*5184*2];
    JSAMPROW lines[3][8];
    JSAMPARRAY planes[3]={lines[0],lines[1],lines[2]};
    for(unsigned y=0;y<c.output_height;y+=8) {
        for(unsigned z=0;z<3;z++) for(unsigned j=0;j<8;j++)
            lines[z][j]=p+(z==0?0:z==1?8:12)*5184+j*(z?2592:5184);
        assert(jpeg_read_raw_data(&c,planes,8)==8);
        if(y>=n)continue;
        for(unsigned j=0;j<8;j++)for(unsigned x=0;x<2592;x++){
            unsigned char *d=q+4*(j*2592+x);
            d[0]=lines[1][j][x]^128;d[1]=lines[0][j][x*2];
            d[2]=lines[2][j][x]^128;d[3]=lines[0][j][x*2+1];
        }
        assert(fwrite(q,1,sizeof(q),stdout)==sizeof(q));
    }
    assert(jpeg_finish_decompress(&c)&&!c.err->num_warnings);
    jpeg_destroy_decompress(&c);
    return 0;
}
