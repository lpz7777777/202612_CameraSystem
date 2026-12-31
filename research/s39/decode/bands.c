/* SPDX-License-Identifier: GPL-2.0-or-later
 * Trusted Canon 700D original, validated HT/SOF/SOS, one scan, no DRI.
 * Host-side verification only. The full frames and restored scan exist
 * solely to compare independent bands with the uninterrupted original. */
#define main legacy_tiles_main
#include "../../s32/decoder/tiles.c"
#undef main

int main(int argc,char **argv) {
    assert(argc==5);
    unsigned n=(unsigned)atoi(argv[1]),head=atoi(argv[2]),sof=atoi(argv[3]),rows=atoi(argv[4]);
    assert(rows>=8 && rows<=96 && !(rows%8) && n<=24*1024*1024 && head<=4096 && head+2<n && sof+8<head);
    unsigned char *src=malloc(n),*restored=malloc(n),*full=malloc(FULL*2);
    const unsigned cap=5*1024*1024;
    unsigned char *part=malloc(cap);
    assert(src && restored && full && part && fread(src,1,n,stdin)==n);
    assert(src[sof]==255 && src[sof+1]==192 && src[n-2]==255 && src[n-1]==217);
    memcpy(part,src,head);
    struct reader r={src+head,src+n-2,0,0,0};
    struct output dest={restored,0,n};
    struct stitch join={.sink=accept,.opaque=&dest};
    int predict[3]={0};
    decode(src,n,5184,3456,full,0,0,0);
    for(unsigned y=0;y<3456;y+=rows) {
        unsigned height=(y+rows>3456?3456-y:rows);
        unsigned mcus=height/8*324;
        part[sof+5]=0;part[sof+6]=(unsigned char)height;
        struct output piece={part,head,cap};
        struct stitch split={.sink=accept,.opaque=&piece};
        assert(change(&r,&split,predict,mcus));
        assert(finish_bits(&split,255) && piece.used<=cap-2);
        unsigned end=piece.used;
        part[end]=255;part[end+1]=217;
        decode(part,end+2,5184,height,full,0,y,1);
        struct reader in={part+head,part+end,0,0,0};
        int zero[3]={0};
        assert(change(&in,&join,zero,mcus));
        assert(in.p==in.end && in.available<8 && !(~in.word&((1u<<in.available)-1)));
        assert(!memcmp(zero,predict,sizeof(zero)));
        memcpy(join.dc,zero,sizeof(zero));
        assert(fwrite(&end,sizeof(end),1,stdout)==1 && fwrite(part,1,end+2,stdout)==end+2);
    }
    assert(r.p==r.end && r.available<8);
    unsigned mask=(1u<<r.available)-1;
    assert((r.word&mask)==0 || (r.word&mask)==mask);
    assert(finish_bits(&join,r.word&mask));
    assert(dest.used==n-head-2 && !memcmp(restored,src+head,dest.used));
    free(part);free(restored);free(full);free(src);return 0;
}
