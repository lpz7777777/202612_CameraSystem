/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include "jpeglib.h"
enum {W=5184,H=3456};
static unsigned char row[2*W],y[8][W],u[8][W/2],v[8][W/2];
static unsigned int table[2][64];
static unsigned long scan(FILE *f,int alt){
    struct jpeg_compress_struct c={0};
    struct jpeg_error_mgr err;
    unsigned char *p=NULL;
    unsigned long len=0;
    c.err=jpeg_std_error(&err);jpeg_create_compress(&c);
    jpeg_mem_dest(&c,&p,&len);
    c.image_width=W;c.image_height=H;c.input_components=3;c.in_color_space=JCS_YCbCr;
    jpeg_set_defaults(&c);jpeg_set_quality(&c,95,TRUE);
    if(alt)for(int i=0;i<2;i++)jpeg_add_quant_table(&c,i,table[i],100,TRUE);
    c.write_JFIF_header=FALSE;c.write_Adobe_marker=FALSE;c.dct_method=JDCT_ISLOW;
    c.raw_data_in=TRUE;c.comp_info[0].v_samp_factor=1;
    assert(c.comp_info[0].h_samp_factor==2 && !c.optimize_coding);
    jpeg_start_compress(&c,TRUE);
    JSAMPROW a[8],b[8],d[8]; JSAMPARRAY planes[3]={a,b,d};
    rewind(f);
    for(int k=0;k<H;k+=8){
        for(int j=0;j<8;j++){
            a[j]=y[j];b[j]=u[j];d[j]=v[j];
            assert(fread(row,1,2*W,f)==2*W);
            for(int i=0;i<W;i+=2){
                u[j][i/2]=row[i*2]^128;
                y[j][i]=row[i*2+1];
                v[j][i/2]=row[i*2+2]^128;
                y[j][i+1]=row[i*2+3];
            }
        }
        assert(jpeg_write_raw_data(&c,planes,8)==8);
    }
    assert(fgetc(f)==EOF && !ferror(f));
    jpeg_finish_compress(&c);assert(!err.num_warnings);
    jpeg_destroy_compress(&c);
    assert(p[0]==255 && p[1]==216 && p[len-2]==255 && p[len-1]==217);
    unsigned pos=2;
    for(;;){
        assert(pos+4<len && p[pos]==255);
        unsigned code=p[pos+1],n=p[pos+2]*256+p[pos+3];
        assert(n>=2 && pos+n+2<len-2);pos+=n+2;
        if(code==218)break;
    }
    free(p);
    return len-pos-2;
}
int main(int argc,char **argv){
    assert(argc==3);
    FILE *f=fopen(argv[1],"rb"),*g=fopen(argv[2],"rb");assert(f && g);
    struct jpeg_decompress_struct d={0};struct jpeg_error_mgr err;
    d.err=jpeg_std_error(&err);jpeg_create_decompress(&d);
    jpeg_stdio_src(&d,g);assert(jpeg_read_header(&d,TRUE)==JPEG_HEADER_OK);
    assert(d.num_components==3 && d.image_width==160 && d.image_height==120);
    for(int i=0;i<2;i++){
        assert(d.quant_tbl_ptrs[i]);
        for(int x=0;x<64;x++){
            table[i][x]=d.quant_tbl_ptrs[i]->quantval[x];
            assert(table[i][x]==1);
        }
    }
    jpeg_destroy_decompress(&d);fclose(g);
    unsigned long a=scan(f,0),b=scan(f,1);
    printf("%lu %lu\n",a,b);
    fclose(f);
}
