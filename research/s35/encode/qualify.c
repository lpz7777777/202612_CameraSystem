/* SPDX-License-Identifier: GPL-2.0-or-later
 * Offline candidate qualification. No hardware registers, image export or transport. */
#define main s34_main_not_used
#include "../../s34/encode/replay.c"
#undef main
#include "outcheck.h"
#include <limits.h>
_Static_assert((int)T==(int)OUT_W && (int)CAP==(int)OUT_CAP && (int)G==(int)OUT_PAD,"profile");
static uint8_t expected[N],actual[N],candidate[N];
static unsigned counter;
static void decode(unsigned char *dest,unsigned char *src,unsigned n)
{
    struct jpeg_decompress_struct d={0};struct jpeg_error_mgr err;
    d.err=jpeg_std_error(&err);
    jpeg_create_decompress(&d);jpeg_mem_src(&d,src,n);
    assert(jpeg_read_header(&d,TRUE)==JPEG_HEADER_OK && d.image_width==T && d.image_height==8);
    d.raw_data_out=TRUE;d.do_fancy_upsampling=FALSE;d.dct_method=JDCT_ISLOW;
    assert(jpeg_start_decompress(&d) && d.num_components==3 && d.max_v_samp_factor==1);
    JSAMPROW row[3][8]; JSAMPARRAY planes[3]={row[0],row[1],row[2]};
    lines(row,dest,T,8,0);
    assert(jpeg_read_raw_data(&d,planes,8)==8);
    assert(jpeg_finish_decompress(&d) && !err.num_warnings);
    jpeg_destroy_decompress(&d);
}
static enum verdict qualify(unsigned n)
{
    enum verdict v=check_codec_bytes(saved,sizeof(saved),n,counter);
    if (v!=VALID)return v;
    decode(actual,saved+G,n);
    return memcmp(actual,expected,N)?WRONG_PIXELS:VALID;
}
static unsigned make(const unsigned kind) {
    unsigned state=2822001;
    for (unsigned i=0;i<N;i++) {
        state=1664525u*state+1013904223u;
        unsigned x=i%(i<N/2?T:T/2);
        blockdata[i]=kind==0?128:kind==1?(((x/8)^i)&1?0:255):
          kind==2?(i<N/2?16+x*219/T:i<3*N/4?72:210):state>>24;
    }
    memset(coded,0xa5,sizeof(coded));memset(saved,0x5a,sizeof(saved));
    unsigned char *p=coded+G;
    unsigned long len=CAP;
    encode(blockdata,T,8,&p,&len);
    assert(p==coded+G && len<=OUT_LIMIT);
    decode(expected,p,len);
    unsigned sent=0;
    for (unsigned i=0;i<WRITES && sent<len;i++){
        unsigned pos=writes[i][0],n=writes[i][1];
        assert(pos==sent && n<=CAP-sent);
        if (n>len-sent)n=len-sent;
        memcpy(saved+G+pos,p+sent,n);sent+=n;
    }
    assert(sent==len);
    counter=sent;
    return sent;
}
int main(void) {
    unsigned bad_headers=0,shortened=0,poison=0,rejected=0;
    for (unsigned k=0;k<4;k++) {
        unsigned n=make(k);
        assert(qualify(n)==VALID);
        printf("%u ",n);
        unsigned char *p=saved+G;
        for (unsigned i=0;i<sizeof(header)+2;i++){
            p[i]^=1;
            assert(qualify(n)==WRONG_HEADER);bad_headers++;p[i]^=1;
        }
        for (unsigned i=0;i<G;i++) {
            saved[i]^=1;assert(qualify(n)==WRONG_PADDING);saved[i]^=1;
            p[CAP+i]^=1;assert(qualify(n)==WRONG_PADDING);p[CAP+i]^=1;
            poison+=2;
        }
        for (unsigned i=sizeof(header)+2;i<n-2;i+=7) {
            unsigned char a=p[i],b=p[i+1];
            p[i]=255;p[i+1]=217;
            assert(check_codec_bytes(saved,sizeof(saved),i+2,i+2)!=VALID);
            p[i]=a;p[i+1]=b;shortened++;
        }
        assert(check_codec_bytes(NULL,0,0,0)==WRONG_LENGTH);
        assert(check_codec_bytes(saved,sizeof(saved)-1,n,n)==WRONG_LENGTH);
        unsigned lengths[]={0,1,OUT_LIMIT+1,CAP,UINT_MAX};
        for (unsigned i=0;i<sizeof(lengths)/sizeof(unsigned);i++) {
            unsigned len=lengths[i];
            assert(check_codec_bytes(saved,sizeof(saved),len,len)==WRONG_LENGTH);
            rejected++;
        }
        assert(qualify(n-1)==WRONG_LENGTH);
        p[n]=255;p[n+1]=217;
        assert(check_codec_bytes(saved,sizeof(saved),n+2,n+2)==WRONG_BITS);
        p[n-2]^=1;assert(qualify(n)==WRONG_HEADER);p[n-2]^=1;
        if(k==2) {
            /* A valid wrong-source tile must not pass on marker checks alone. */
            memcpy(candidate,blockdata,N/2);
            memcpy(candidate+N/2,blockdata+3*N/4,N/4);
            memcpy(candidate+3*N/4,blockdata+N/2,N/4);
            unsigned char *dest=p;unsigned long m=CAP;
            encode(candidate,T,8,&dest,&m);
            assert(dest==p && m<OUT_LIMIT);
            counter=m;
            assert(qualify(m)==WRONG_PIXELS);
        }
    }
    printf("%u %u %u %u\n",bad_headers,shortened,poison,rejected);
    return 0;
}
