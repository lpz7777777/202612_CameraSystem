/* SPDX-License-Identifier: GPL-2.0-or-later
 * S35 host comparison against an existing camera JPEG. Only the signed
 * UYVY packer is shared with the ARM arithmetic test. No hardware access.
 * stdout: entropy bytes, tile count, largest tile bytes, Y/Cb/Cr sample count.
 */
#ifdef NDEBUG
#error "Tests require assertions"
#endif
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include "jpeglib.h"
#include "stitch.c"
#include "runs.h"

enum { W=5184, H=3456, T=1728, N=T*16, G=4096, CAP=131072 };
static uint8_t rgb[W*3], src[24<<20], band[W*16], bus[N], blockdata[N];
static uint8_t coded[CAP+2*G], saved[CAP+2*G];
static const unsigned char *full=src;
void s35_pack(const unsigned char *, unsigned char *, unsigned);
static unsigned long total;
static unsigned written;

static int match(void *p, const unsigned char *b, unsigned n) {
    (void)p;
    if(n>total-written)return 0;
    for(unsigned i=0;i<n;i++)if (full[written+i]!=b[i]){
        fprintf(stderr,"First mismatch at file offset %u\n",written+i);
        return 0;
    }
    written+=n;
    return 1;
}
static void lines(JSAMPROW row[3][8], unsigned char *b, unsigned w, unsigned h, unsigned y){
    for(unsigned z=0;z<3;z++)for(unsigned i=0;i<8;i++)
        row[z][i]=b+(z==0?0:z==1?w*h:w*h*3/2)+(y+i)*(z?w/2:w);
}
static unsigned read_reference(const char *name){
    FILE *f=fopen(name,"rb");
    assert(f);
    total=fread(src,1,sizeof(src),f);
    assert(total<sizeof(src) && feof(f) && !ferror(f));
    assert(fclose(f)==0);
    assert(total>sizeof(header)+4 && src[0]==255 && src[1]==216);
    unsigned off=2;
    while (off+4<=total && src[off]==255 && src[off+1]>=224 && src[off+1]<=239){
        unsigned size=src[off+2]*256u+src[off+3];
        assert(size>=2 && off+size+2<=total);
        off+=2+size;
    }
    assert(off+sizeof(header)+2<total && !memcmp(src+off,header,sizeof(header)));
    assert(src[total-2]==255 && src[total-1]==217);
    return off;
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
/* Reconstruct the raw planes from the ROM-derived ordering of 128-pixel
 * columns. Compare each four-byte packet with the same location in the band. */
static void unpack(unsigned t){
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
            unsigned i=j*T+x, k=2*(j*W+t*T+x);
            assert(!memcmp(bus+n,band+k,4));
            blockdata[T*8+i/2]=bus[n++]^128u;
            blockdata[i]=bus[n++];
            blockdata[T*12+i/2]=bus[n++]^128u;
            blockdata[i+1]=bus[n++];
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
int main(int argc, char **argv){
    if (argc!=3) return 2;
    FILE *in=fopen(argv[1],"rb");
    assert(in);
    unsigned off=read_reference(argv[2]);
    written=off;
    struct stitch s={0};
    assert(st_start(&s,8,match,NULL));
    unsigned hi=0,tiles=0;
    for(unsigned y=0;y<H;y+=8){
        for(unsigned row=0;row<8;row++){
            assert(fread(rgb,1,sizeof(rgb),in)==sizeof(rgb));
            s35_pack(rgb,band+2*W*row,W);
        }
        for(unsigned t=0;t<3;t++){
            unpack(t);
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
    assert(fgetc(in)==EOF && !ferror(in) && fclose(in)==0);
    printf("%u %u %u %u\n",written-off-(unsigned)sizeof(header)-2,tiles,hi,W*H*2u);
    return 0;
}
