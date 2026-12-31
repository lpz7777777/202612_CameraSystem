/* SPDX-License-Identifier: GPL-2.0-or-later
 * Offline only. Exercise the actual DC/AC primitives from S30, without a
 * quantization assumption. Input verified against fixed Huffman tables. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <assert.h>
#include "jpeglib.h"
#include "stitch.c"
#define FULL (5184u*3456u)
struct output {unsigned char *bytes;unsigned used,cap;};
static int accept(void *opaque,const unsigned char *src,unsigned n) {
    struct output *d=opaque;
    if(n>d->cap-d->used) return 0;
    memcpy(d->bytes+d->used,src,n);d->used+=n;return 1;
}
static int change(struct reader *r,struct stitch *w,int *pred,unsigned mcus) {
    for(unsigned m=0;m<mcus;m++) {
        if(!block(r,w,pred,0,!m)||!block(r,w,pred,0,0)||
           !block(r,w,pred+1,1,!m)||!block(r,w,pred+2,2,!m)) return 0;
    }
    return drain(r,w);
}
static int finish_bits(struct stitch *w,unsigned fill){
    return put(w,fill,(8-w->bits)&7) && flush(w);
}
/* No chroma interpolation across tile edges. Compare raw planar samples
 * against the same IJG inverse DCT on the uninterrupted original scan. */
static void decode(unsigned char *jpeg,unsigned n,unsigned w,unsigned h,
                   unsigned char *frame,unsigned x0,unsigned y0,int compare) {
    struct jpeg_decompress_struct c={0};struct jpeg_error_mgr err;
    c.err=jpeg_std_error(&err);jpeg_create_decompress(&c);
    jpeg_mem_src(&c,jpeg,n);
    assert(jpeg_read_header(&c,TRUE)==JPEG_HEADER_OK);
    assert(c.image_width==w && c.image_height==h && c.num_components==3);
    c.raw_data_out=TRUE; c.do_fancy_upsampling=FALSE;
    c.dct_method=JDCT_ISLOW;
    assert(jpeg_start_decompress(&c));
    assert(c.output_width==w && c.output_height==h && c.max_v_samp_factor==1);
    unsigned char samples[8*5184*2];JSAMPROW lines[3][8];
    JSAMPARRAY planes[3]={lines[0],lines[1],lines[2]};
    for(unsigned y=0;y<h;y+=8) {
        for(unsigned z=0;z<3;z++) for(unsigned j=0;j<8;j++)
            lines[z][j]=samples+(z==0?0:z==1?8:12)*w+j*(z?w/2:w);
        assert(jpeg_read_raw_data(&c,planes,8)==8);
        for(unsigned z=0;z<3;z++) for(unsigned j=0;j<8;j++){
            unsigned offset=z==0?0:z==1?FULL:FULL+FULL/2;
            unsigned char *a=frame+offset+((y0+y+j)*5184+x0)/(z?2:1);
            if(compare)assert(!memcmp(a,lines[z][j],z?w/2:w));
            else memcpy(a,lines[z][j],z?w/2:w);
        }
    }
    assert(jpeg_finish_decompress(&c)&&!c.err->num_warnings);
    jpeg_destroy_decompress(&c);
}
int main(int argc,char **argv) {
    assert(argc==5);
    unsigned n=(unsigned)atoi(argv[1]),begin=atoi(argv[2]),sof=atoi(argv[3]),k=atoi(argv[4]);
    assert(k>=1 && k<=4 && 324%k==0 && n<=24*1024*1024 && begin<=4096 && begin+2<n && sof+8<begin);
    unsigned w=5184/k,nt=432*k;
    unsigned char *src=malloc(n),*restored=malloc(n),*full=malloc(FULL*2);
    unsigned cap=4096*((607+(383940+k-1)/k+4095)/4096);
    unsigned char *part=malloc(cap);
    assert(src && restored && full && part && fread(src,1,n,stdin)==n);
    assert(src[sof]==255 && src[sof+1]==192 && src[n-2]==255 && src[n-1]==217);
    memcpy(part,src,begin);part[sof+5]=0;part[sof+6]=8;part[sof+7]=w>>8;part[sof+8]=w;
    struct reader r={src+begin,src+n-2,0,0,0};
    struct output dest={restored,0,n};
    struct stitch join={.sink=accept,.opaque=&dest};
    int predict[3]={0};
    unsigned hi=0,total=0;
    decode(src,n,5184,3456,full,0,0,0);
    for (unsigned i=0;i<nt;i++) {
        struct output piece={part,begin,cap};
        struct stitch split={.sink=accept,.opaque=&piece};
        assert(change(&r,&split,predict,324/k));
        assert(finish_bits(&split,255) && piece.used<=cap-2);
        unsigned end=piece.used;
        part[end]=255;part[end+1]=217;
        if(end+2>hi)hi=end+2;
        total+=end+2;
        decode(part,end+2,w,8,full,(i%k)*w,(i/k)*8,1);
        struct reader in={part+begin,part+end,0,0,0};
        int zero[3]={0};
        assert(change(&in,&join,zero,324/k));
        assert(in.p==in.end && in.available<8 && !(~in.word&((1u<<in.available)-1)));
        assert(!memcmp(zero,predict,sizeof(zero)));
        memcpy(join.dc,zero,sizeof(zero));
    }
    assert(r.p==r.end && r.available<8);
    unsigned mask=(1u<<r.available)-1;
    assert((r.word&mask)==0 || (r.word&mask)==mask);
    assert(finish_bits(&join,r.word&mask));
    assert(dest.used==n-begin-2 && !memcmp(restored,src+begin,dest.used));
    printf("%u %u %u %u %u %u\n",w,nt,cap,hi,total,FULL*2);
    free(part);free(restored);free(full);free(src);return 0;
}
