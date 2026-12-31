/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host-only reference for 700D full-width, 8-bit, 4:2:2 JPEG tests.
 * Build against IJG 10. Only the test harness calls these functions.
 */
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "jpeglib.h"

enum { W=5184, H=3456 };

/* RGB -> full-range, unsigned UYVY. Match the S28 IJG component rounding
 * BEFORE downsampling Cb and Cr; alternating bias is per pair and per row.
 * This is a candidate format. No camera channel layout is inferred here. */
static int Y(const unsigned char *p)
{
    return (19595*p[0]+38470*p[1]+7471*p[2]+32768)>>16;
}

static int U(const unsigned char *p)
{
    return (-11058*p[0]-21710*p[1]+32768*p[2]+8421375)>>16;
}

static int V(const unsigned char *p)
{
    return (32768*p[0]-27439*p[1]-5329*p[2]+8421375)>>16;
}

int pack(const unsigned char *p, int h, int round_up, unsigned char *dst)
{
    if (h <= 0 || h > H || !p || !dst) return 0;
    for (int j=0; j<h; j++) {
        for (int i=0; i<W/2; i++, p+=6, dst+=4) {
            int b=round_up ? 1 : i&1;
            dst[0]=(U(p)+U(p+3)+b)>>1;
            dst[1]=Y(p);
            dst[2]=(V(p)+V(p+3)+b)>>1;
            dst[3]=Y(p+3);
        }
    }
    return 1;
}

/* Each band uses a completely new IJG encoder. For packed inputs, reshuffle
 * the bytes to planar 4:2:2 and bypass IJG colour conversion/downsampling. */
size_t encode(const unsigned char *src, int h, int packed, unsigned restart,
              unsigned char **output)
{
    if (!src || !output || (h%8) || h<=0 || h>H || restart>65535u) return 0;
    struct jpeg_compress_struct c;
    struct jpeg_error_mgr e;
    c.err=jpeg_std_error(&e);
    jpeg_create_compress(&c);
    *output=NULL;
    size_t bytes=0;
    jpeg_mem_dest(&c,output,&bytes);
    c.image_width=W;
    c.image_height=h;
    c.input_components=3;
    c.in_color_space=packed ? JCS_YCbCr : JCS_RGB;
    jpeg_set_defaults(&c);
    jpeg_set_quality(&c,95,TRUE);
    c.comp_info[0].h_samp_factor=2;
    c.comp_info[0].v_samp_factor=1;
    c.dct_method=JDCT_ISLOW;
    c.do_fancy_downsampling=FALSE;
    c.raw_data_in=packed;
    c.write_JFIF_header=FALSE;
    c.write_Adobe_marker=FALSE;
    c.optimize_coding=FALSE;
    c.restart_interval=restart;
    jpeg_start_compress(&c,TRUE);
    if (packed) {
        unsigned char mcu_rows[8][W*2];
        JSAMPROW y[8],cb[8],cr[8];
        JSAMPARRAY planes[3]={y,cb,cr};
        for (int i=0; i<8; i++) {
            y[i]=mcu_rows[i];
            cb[i]=y[i]+W;
            cr[i]=cb[i]+W/2;
        }
        for (int j=0; j<h; j+=8) {
            for(int i=0; i<8; i++) {
                for (int x=0; x<W; x+=2, src+=4) {
                    y[i][x]=src[1]; y[i][x+1]=src[3];
                    cb[i][x/2]=src[0]; cr[i][x/2]=src[2];
                }
            }
            if (jpeg_write_raw_data(&c,planes,8)!=8) abort();
        }
    } else {
        for (int j=0; j<h; j++, src+=3*W) {
            JSAMPROW row=(JSAMPROW)src;
            if (jpeg_write_scanlines(&c,&row,1)!=1) abort();
        }
    }
    jpeg_finish_compress(&c);
    jpeg_destroy_compress(&c);
    return e.num_warnings ? 0 : bytes;
}

void drop(void *p) { free(p); }

/* Compare decoded RGB scanlines, including every boundary. Use strict
 * warning handling so a damaged scan cannot pass by decoder concealment. */
static void open_full(struct jpeg_decompress_struct *d, struct jpeg_error_mgr *e,
                      const unsigned char *p, size_t n, int fancy)
{
    d->err=jpeg_std_error(e);
    jpeg_create_decompress(d);
    jpeg_mem_src(d,p,n);
    if (jpeg_read_header(d,TRUE)!=JPEG_HEADER_OK || d->image_width!=W ||
        d->image_height!=H || !d->is_baseline || d->num_components!=3) abort();
    d->dct_method=JDCT_ISLOW;
    d->out_color_space=JCS_RGB;
    d->do_fancy_upsampling=fancy;
    if (!jpeg_start_decompress(d) || d->output_components!=3) abort();
}

int compare(const unsigned char *p, size_t pn, const unsigned char *q, size_t qn, int fancy)
{
    struct jpeg_decompress_struct a,b;
    struct jpeg_error_mgr ea,eb;
    open_full(&a,&ea,p,pn,fancy);
    open_full(&b,&eb,q,qn,fancy);
    int changed=0;
    for (int j=0; j<H; j++) {
        unsigned char x[3*W],y[3*W];
        JSAMPROW xp=x,yp=y;
        if (jpeg_read_scanlines(&a,&xp,1)!=1 || jpeg_read_scanlines(&b,&yp,1)!=1) abort();
        if (memcmp(x,y,sizeof(x))) {
            for (int i=0; i<3*W; i+=3)
                changed+=(x[i]!=y[i] || x[i+1]!=y[i+1] || x[i+2]!=y[i+2]);
        }
    }
    if (!jpeg_finish_decompress(&a) || !jpeg_finish_decompress(&b)) abort();
    jpeg_destroy_decompress(&a);
    jpeg_destroy_decompress(&b);
    return ea.num_warnings || eb.num_warnings ? -1 : changed;
}
