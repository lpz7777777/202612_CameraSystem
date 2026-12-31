/* SPDX-License-Identifier: GPL-2.0-or-later
 * Offline streaming scan converter. No inverse DCT or per-frame coefficient array.
 * Caller has independently validated the exact 4:2:2 baseline Huffman profile.
 */
#include "stitch.c"
#include "codes.h"

struct bands39 {
    struct stitch st;
    unsigned tiles,seen;
};

static int signed_value(const struct reader *r,unsigned tag) {
    unsigned n=(tag>>5)&15;
    int a=(int)((r->word>>r->available)&((1u<<n)-1));
    if(n && a<(1<<(n-1)))a-=(int)((1u<<n)-1);
    return a;
}

/* The output divisors are 1..12. A table-driven reciprocal removes division.
 * Values entering this path are from a verified all-ones quantization profile. */
static int rounded(int v,unsigned component,unsigned k) {
    unsigned index=64*!!component+k;
    unsigned a=(unsigned)(v<0?-v:v);
    int q=(int)(((a+halves[index])*inverse[index])>>20);
    return v<0?-q:q;
}

static int emit_value(struct stitch *s,int v,unsigned chroma,unsigned ac_code,unsigned run) {
    unsigned a=(unsigned)(v<0?-v:v);
    unsigned n=a ? 32-__builtin_clz(a):0;
    if(n>(ac_code?10u:11u) || run>15)return 0;
    unsigned code=ac_code?(chroma?out_c:out_y)[run*16+n]:(chroma?put_dc:put_dy)[n];
    if(!code || !put(s,code>>5,code&31))return 0;
    return n==0 || put(s,(unsigned)(v<0?v-1:v),n);
}

static int split_block(struct reader *r,struct stitch *s,int *pred,unsigned c) {
    unsigned tag=lookup(r,0,c?dc:dy);
    if(!tag)return 0;
    *pred+=signed_value(r,tag);
    if(*pred < -1024 || *pred > 1023)return 0;
    int dst=rounded(*pred,c,0);
    if(!emit_value(s,dst-s->dc[c],c,0,0))return 0;
    s->dc[c]=dst;
    unsigned k=1,last=0;
    for(;k<64;){
        unsigned symbol=lookup(r,0,c?ac:ay);
        if(!symbol)return 0;
        unsigned advance=symbol>>9;
        if(!advance)break; /* EOB */
        k+=advance;
        if(k>64)return 0;
        int val=rounded(signed_value(r,symbol),c,k-1);
        if(!val)continue;
        unsigned run=k-last-2;
        for(;run>=16;run-=16)if(!emit_value(s,0,c,1,15))return 0;
        if(!emit_value(s,val,c,1,run))return 0;
        last=k-1;
    }
    return last==63 || emit_value(s,0,c,1,0);
}

int begin39(struct bands39 *b,unsigned width,st_sink sink,void *opaque){
    if(!b || (width!=1728 && width!=5184))return 0;
    b->tiles=width==1728?3:1;
    b->seen=0;
    return st_start(&b->st,8,sink,opaque);
}

int piece39(struct bands39 *b,unsigned index,const unsigned char *scan,unsigned length,int ones){
    if(!b || b->st.state!=ACTIVE)return 0;
    struct stitch *s=&b->st;
    s->state=FAIL;
    if(index!=b->seen || index>=432*b->tiles || !scan || !length || length>(b->tiles==3?174762:524288))return 0;
    struct reader r={scan,scan+length,0,0,0};
    int predictor[3]={0,0,0};
    unsigned n=b->tiles==3?108:324;
    for(unsigned m=0;m<n;m++)for(unsigned k=0;k<4;k++){
        unsigned c=k>1?k-1:0;
        if(ones){
            if(!split_block(&r,s,&predictor[c],c))return 0;
        } else if(!block(&r,s,&predictor[c],c,!m && k!=1))return 0;
    }
    if(r.p!=r.end || r.available>=8 || ((~r.word)&((1u<<r.available)-1)))return 0;
    if(!ones){
        if(!drain(&r,s))return 0;
        for(int i=0;i<3;i++)s->dc[i]=predictor[i];
    }
    b->seen++;
    s->next=b->tiles==3 ? b->seen/3 : b->seen;
    s->state=ACTIVE;
    return 1;
}
int end39(struct bands39 *b){return b && b->seen==432*b->tiles && st_finish(&b->st);}
