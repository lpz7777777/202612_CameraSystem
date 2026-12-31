/* SPDX-License-Identifier: GPL-2.0-or-later
 * Derived from research/s33/driver/color.c.
 * Isolated reference image. Input is a checked Studio JPEG header only.
 * Output is planar 4:2:2 source, decoded planes, then a synthetic JPEG.
 * No camera, storage or camera API. */
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "jpeglib.h"

enum {W=160,H=120,N=W*H*2,CAP=131072,G=4096};
static uint8_t input[N+2*G],decoded[N+2*G],encoded[CAP+2*G];

static void fill(unsigned char *s) {
    unsigned state=0x700d;
    for (unsigned y=0;y<H;y++) {
        for (unsigned x=0;x<W;x++) {
            unsigned k=y*W+x;
            state=state*1664525u+1013904223u;
            s[k]=(x<48 ? x*255/47 : x<112 ? (x/8+y)%2*255 : state>>24);
            if (!(x&1)) {
                s[W*H+k/2]=(x<48 ? 128 : x<112 ? (x/16)%2*255 : state>>16);
                s[W*H*3/2+k/2]=(x<48 ? 128 : x<112 ? ((x/16+y)%2)*255 : state>>8);
            }
        }
    }
}

static void planes(JSAMPROW rows[3][H],uint8_t *s) {
    for (unsigned z=0;z<3;z++) for (unsigned y=0;y<H;y++)
        rows[z][y]=s+(z==0?0:z==1?W*H:W*H*3/2)+y*(z?W/2:W);
}

static void check(const uint8_t *p,unsigned n) {
    for (unsigned i=0;i<G;i++) assert(p[i]==0xa5 && p[G+n+i]==0xa5);
}
int main(void) {
    memset(input,0xa5,sizeof(input));
    memset(decoded,0xa5,sizeof(decoded));
    memset(encoded,0xa5,sizeof(encoded));
    fill(input+G);
    struct jpeg_error_mgr err,derr;
    struct jpeg_decompress_struct d={0};
    struct jpeg_compress_struct c={0};
    d.err=jpeg_std_error(&derr);
    jpeg_create_decompress(&d);
    uint8_t header[2048];
    size_t size=fread(header,1,sizeof(header),stdin);
    assert(size>4 && size<sizeof(header));
    jpeg_mem_src(&d,header,size);
    assert(jpeg_read_header(&d,TRUE)==JPEG_HEADER_OK);
    assert(d.image_width==W && d.image_height==H && d.num_components==3);
    assert(d.comp_info[0].h_samp_factor==2 && d.comp_info[0].v_samp_factor==1);
    c.err=jpeg_std_error(&err);
    jpeg_create_compress(&c);
    unsigned char *blob=encoded+G;
    unsigned long count=CAP;
    jpeg_mem_dest(&c,&blob,&count);
    c.image_width=W;c.image_height=H;c.input_components=3;c.in_color_space=JCS_YCbCr;
    jpeg_set_defaults(&c);
    c.write_JFIF_header=FALSE;
    c.write_Adobe_marker=FALSE;
    c.dct_method=JDCT_ISLOW;
    c.raw_data_in=TRUE;
    for (int i=0;i<3;i++) {
        c.comp_info[i].h_samp_factor=(i==0?2:1);
        c.comp_info[i].v_samp_factor=1;
    }
    for (int i=0;i<2;i++) {
        assert(d.quant_tbl_ptrs[i] && d.dc_huff_tbl_ptrs[i] && d.ac_huff_tbl_ptrs[i]);
        if (!c.quant_tbl_ptrs[i]) c.quant_tbl_ptrs[i]=jpeg_alloc_quant_table((j_common_ptr)&c);
        if (!c.dc_huff_tbl_ptrs[i]) c.dc_huff_tbl_ptrs[i]=jpeg_alloc_huff_table((j_common_ptr)&c);
        if (!c.ac_huff_tbl_ptrs[i]) c.ac_huff_tbl_ptrs[i]=jpeg_alloc_huff_table((j_common_ptr)&c);
        *c.quant_tbl_ptrs[i]=*d.quant_tbl_ptrs[i];
        *c.dc_huff_tbl_ptrs[i]=*d.dc_huff_tbl_ptrs[i];
        *c.ac_huff_tbl_ptrs[i]=*d.ac_huff_tbl_ptrs[i];
    }
    jpeg_destroy_decompress(&d);
    JSAMPROW rows[3][H];
    planes(rows,input+G);
    jpeg_start_compress(&c,TRUE);
    for (unsigned y=0;y<H;y+=8) {
        JSAMPARRAY p[3]={rows[0]+y,rows[1]+y,rows[2]+y};
        assert(jpeg_write_raw_data(&c,p,8)==8);
    }
    jpeg_finish_compress(&c);
    assert(blob==encoded+G && count<CAP && err.num_warnings==0);
    jpeg_destroy_compress(&c);
    jpeg_create_decompress(&d);
    jpeg_mem_src(&d,blob,count);
    assert(jpeg_read_header(&d,TRUE)==JPEG_HEADER_OK);
    d.raw_data_out=TRUE;d.do_fancy_upsampling=FALSE;d.dct_method=JDCT_ISLOW;
    assert(jpeg_start_decompress(&d));
    assert(d.output_width==W && d.output_height==H && d.max_v_samp_factor==1);
    planes(rows,decoded+G);
    for (unsigned y=0;y<H;y+=8) {
        JSAMPARRAY p[3]={rows[0]+y,rows[1]+y,rows[2]+y};
        assert(jpeg_read_raw_data(&d,p,8)==8);
    }
    assert(jpeg_finish_decompress(&d) && derr.num_warnings==0);
    jpeg_destroy_decompress(&d);
    check(input,N);check(encoded,CAP);check(decoded,N);
    assert(fwrite(input+G,1,N,stdout)==N && fwrite(decoded+G,1,N,stdout)==N);
    assert(fwrite(blob,1,count,stdout)==count);
    return 0;
}
