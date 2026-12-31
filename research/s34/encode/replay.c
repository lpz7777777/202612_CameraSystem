/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host-only. Independent IJG oracle, no JP pixel modelling. Input: trusted
 * archived JPEG. Output: aggregate counts, never image data. */
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include "jpeglib.h"
#include "stitch.c"
#include "runs.h"

enum { W=5184, H=3456, T=1728, N=T*16, G=4096, CAP=131072 };
static uint8_t pixels[W*H*2], src[24<<20], band[W*16], bus[N], blockdata[N];
static uint8_t coded[CAP+2*G], saved[CAP+2*G];
static unsigned char *full;
static unsigned long total;
static unsigned written;

static int match(void *p, const unsigned char *b, unsigned n) {
    (void)p;
    if(n>total-written || memcmp(full+written,b,n)) return 0;
    written+=n;
    return 1;
}
static void lines(JSAMPROW row[3][8], unsigned char *b, unsigned w, unsigned h, unsigned y){
    for(unsigned z=0;z<3;z++)for(unsigned i=0;i<8;i++)
        row[z][i]=b+(z==0?0:z==1?w*h:w*h*3/2)+(y+i)*(z?w/2:w);
}
static void read_image(void){
    struct jpeg_decompress_struct d={0};struct jpeg_error_mgr err;
    d.err=jpeg_std_error(&err);
    unsigned n=fread(src,1,sizeof(src),stdin);
    assert(n && n<sizeof(src));
    jpeg_create_decompress(&d);jpeg_mem_src(&d,src,n);
    assert(jpeg_read_header(&d,TRUE)==JPEG_HEADER_OK && d.image_width==W && d.image_height==H);
    d.raw_data_out=TRUE;d.do_fancy_upsampling=FALSE;d.dct_method=JDCT_ISLOW;
    assert(jpeg_start_decompress(&d) && d.num_components==3 && d.max_v_samp_factor==1);
    JSAMPROW row[3][8]; JSAMPARRAY p[3]={row[0],row[1],row[2]};
    for(unsigned y=0;y<H;y+=8) {
        lines(row,pixels,W,H,y);
        assert(jpeg_read_raw_data(&d,p,8)==8);
    }
    assert(jpeg_finish_decompress(&d) && !err.num_warnings);
    jpeg_destroy_decompress(&d);
}
static void encode(unsigned char *b,unsigned w,unsigned h,unsigned char **out,unsigned long *len){
    struct jpeg_compress_struct c={0};struct jpeg_error_mgr err;
    c.err=jpeg_std_error(&err);jpeg_create_compress(&c);
    jpeg_mem_dest(&c,out,len);
    c.image_width=w;c.image_height=h;c.input_components=3;c.in_color_space=JCS_YCbCr;
    jpeg_set_defaults(&c);jpeg_set_quality(&c,95,TRUE);
    c.write_JFIF_header=FALSE;c.write_Adobe_marker=FALSE;c.dct_method=JDCT_ISLOW;
    c.raw_data_in=TRUE;c.comp_info[0].v_samp_factor=1;
    jpeg_start_compress(&c,TRUE);
    JSAMPROW row[3][8]; JSAMPARRAY p[3]={row[0],row[1],row[2]};
    for(unsigned y=0;y<h;y+=8) {
        lines(row,b,w,h,y);
        assert(jpeg_write_raw_data(&c,p,8)==8);
    }
    jpeg_finish_compress(&c);
    assert(!err.num_warnings);
    jpeg_destroy_compress(&c);
}
static void pack(unsigned y) {
    for(unsigned i=0;i<8*W;i+=2) {
        unsigned k=y*W+i;
        band[2*i]=pixels[W*H+k/2];
        band[2*i+1]=pixels[k];
        band[2*i+2]=pixels[W*H*3/2+k/2];
        band[2*i+3]=pixels[k+1];
    }
}
/* Replay R28 packets into a symbolic port. Reconstruct a tiled raster from
 * its 128-pixel columns + one tail. Assumed UYVY, verified against the source. */
static void unpack(unsigned t,unsigned y){
    unsigned n=0;
    for(unsigned i=0;i<RUNS;i++){
        unsigned a=reads[t][i][0],sz=reads[t][i][1];
        assert(a+sz<=sizeof(band)&&n+sz<=N);
        memcpy(bus+n,band+a,sz);n+=sz;
    }
    assert(n==N);
    n=0;
    for(unsigned col=0;col<T;col+=128)for(unsigned j=0;j<8;j++)
        for(unsigned x=col;x<T && x<col+128;x+=2){
            unsigned i=j*T+x, k=(y+j)*W+t*T+x;
            blockdata[T*8+i/2]=bus[n++];
            blockdata[i]=bus[n++];
            blockdata[T*12+i/2]=bus[n++];
            blockdata[i+1]=bus[n++];
            assert(pixels[k]==blockdata[i] && pixels[k+1]==blockdata[i+1] &&
                   pixels[W*H+k/2]==blockdata[T*8+i/2] && pixels[W*H*3/2+k/2]==blockdata[T*12+i/2]);
        }
    assert(n==N);
}
static int tile(struct stitch *s,unsigned char *data,unsigned n) {
    if(n<sizeof(header)+4 || n>CAP || data[0]!=255 || data[1]!=216 ||
       data[n-2]!=255 || data[n-1]!=217) return 0;
    for(unsigned i=0;i<sizeof(header);i++) {
        unsigned v=i==AT_HEIGHT?0:i==AT_HEIGHT+1?8:i==AT_HEIGHT+2?T>>8:i==AT_HEIGHT+3?T%256:header[i];
        if(data[i+2]!=v)return 0;
    }
    struct reader r={data+2+sizeof(header),data+n-2,0,0,0};
    int pred[3]={0};
    for(unsigned i=0;i<T/16;i++){
        if(!block(&r,s,pred,0,!i)||!block(&r,s,pred,0,0)||
           !block(&r,s,pred+1,1,!i)||!block(&r,s,pred+2,2,!i))return 0;
    }
    if(r.p!=r.end || r.available>=8 || ((~r.word)&((1u<<r.available)-1)) || !drain(&r,s))return 0;
    memcpy(s->dc,pred,sizeof(pred));
    return 1;
}
int main(void){
    read_image();
    encode(pixels,W,H,&full,&total);
    assert(total>sizeof(header)+4 && !memcmp(full+2,header,sizeof(header)));
    written=2;
    struct stitch s={0};
    assert(st_start(&s,8,match,NULL));
    unsigned hi=0,tiles=0;
    for(unsigned y=0;y<H;y+=8){
        pack(y);
        for(unsigned t=0;t<3;t++){
            unpack(t,y);
            memset(coded,0xa5,sizeof(coded));memset(saved,0x5a,sizeof(saved));
            unsigned char *p=coded+G;
            unsigned long len=CAP;
            encode(blockdata,T,8,&p,&len);
            assert(p==coded+G && len<=128587);
            unsigned sent=0;
            for(unsigned i=0;i<WRITES;i++){
                unsigned pos=writes[i][0],n=writes[i][1];
                if(sent>=len)break;
                if(n>len-sent)n=len-sent;
                assert(pos+n<=CAP);
                memcpy(saved+G+pos,p+sent,n);sent+=n;
            }
            assert(sent==len && !memcmp(saved+G,p,len));
            for(unsigned i=0;i<G;i++)assert(coded[i]==0xa5 && coded[G+CAP+i]==0xa5 && saved[i]==0x5a && saved[G+CAP+i]==0x5a);
            assert(tile(&s,saved+G,len));
            if(len>hi)hi=len;
            tiles++;
        }
        s.next++;
    }
    assert(st_finish(&s) && written==total && tiles==1296);
    printf("%u %u %u %u\n",written,tiles,hi,(unsigned)sizeof(pixels));
    free(full);
    return 0;
}
