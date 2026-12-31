/* SPDX-License-Identifier: GPL-2.0-or-later
 * Independent scalar validation: one film context across every stripe, no tile reset.
 * First pass 56+56+...+40 rows, second pass in groups of 8 rows for comparison.
 */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "color.h"
#include "jpeglib.h"

extern void s35_setup(void);
extern void s35_fast_unpack(const unsigned char *,unsigned char *,unsigned);
extern void s35_pack(const unsigned char *,unsigned char *,unsigned);

enum { W=5184,H=3456,DELAY=43 };
static unsigned char stripe[56][2*W],rgb[3*W],render[3*W],row[2*W];
static unsigned char y[8][W],u[8][W/2],v[8][W/2];
static uint32_t lut[(FILM_BIN_SIZE+3)/4];

int main(int argc,char **argv){
    assert(argc==7);
    FILE *in=fopen(argv[1],"rb"),*l=fopen(argv[2],"rb");
    unsigned id=atoi(argv[3]),step=atoi(argv[4]);
    FILE *packed=fopen(argv[5],"wb"),*jpg=fopen(argv[6],"wb");
    assert(in && l && packed && jpg && id>=1 && id<=10 && (step==8 || step==56));
    assert(fread(lut,1,FILM_BIN_SIZE,l)==FILM_BIN_SIZE && fgetc(l)==EOF);
    fclose(l);
    s35_setup();
    unsigned n=film_workspace(W,H);
    assert(n>0 && n<4*1024*1024);
    void *ctx=calloc(1,n);assert(ctx && film_init(ctx,n,lut,FILM_BIN_SIZE,id,W,H)==1);
    struct jpeg_compress_struct c={0};
    struct jpeg_error_mgr err;
    c.err=jpeg_std_error(&err);jpeg_create_compress(&c);jpeg_stdio_dest(&c,jpg);
    c.image_width=W;c.image_height=H;c.input_components=3;c.in_color_space=JCS_YCbCr;
    jpeg_set_defaults(&c);jpeg_set_quality(&c,95,TRUE);
    c.write_JFIF_header=FALSE;c.write_Adobe_marker=FALSE;c.dct_method=JDCT_ISLOW;
    c.raw_data_in=TRUE;c.comp_info[0].v_samp_factor=1;
    assert(c.comp_info[0].h_samp_factor==2 && !c.optimize_coding);
    jpeg_start_compress(&c,TRUE);
    JSAMPROW a[3][8]; JSAMPARRAY p[3]={a[0],a[1],a[2]};
    for(int j=0;j<8;j++){a[0][j]=y[j];a[1][j]=u[j];a[2][j]=v[j];}
    unsigned out=0;
    for(unsigned base=0;base<=H;){
        unsigned count=base==H?DELAY:(H-base<step?H-base:step);
        if(base<H)assert(fread(stripe,2*W,count,in)==count);
        for(unsigned i=0;i<count;i++){
            if(base<H)s35_fast_unpack(stripe[i],rgb,W);
            int have=film_row(ctx,base<H?rgb:NULL,render);
            assert(have==(base+i>=DELAY));
            if(!have)continue;
            s35_pack(render,row,W);
            assert(fwrite(row,1,sizeof(row),packed)==sizeof(row));
            unsigned j=out%8;
            for(int x=0;x<W;x+=2){
                y[j][x]=row[2*x+1];y[j][x+1]=row[2*x+3];
                u[j][x/2]=row[2*x]^128;v[j][x/2]=row[2*x+2]^128;
            }
            if(j==7)assert(jpeg_write_raw_data(&c,p,8)==8);
            out++;
        }
        base+=count;
        assert(out==(base>DELAY?base-DELAY:0));
    }
    assert(out==H && fgetc(in)==EOF && !ferror(in));
    jpeg_finish_compress(&c);assert(!err.num_warnings);jpeg_destroy_compress(&c);
    assert(!fclose(in) && !fclose(packed) && !fclose(jpg));
    free(ctx);
    return 0;
}
