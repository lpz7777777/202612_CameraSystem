/* SPDX-License-Identifier: GPL-2.0-or-later
 * Experimental entropy scan. Offline only, validated Canon tables and 4:2:2.
 * Recode three DC deltas of the first MCU. All other symbols are copied
 * in byte groups, using a separate traversal to find the exact end bit.
 * Any error invalidates the complete target, including prior strips.
 */
#include "stitch.c"
#include "fast_tables.h"

/* Wide prefix tables combine common AC symbols and amplitudes. A fused
 * entry may not cross an implicit end at coefficient 63. The slow lookup
 * below handles exact block endings, long prefixes and truncated tails. */
static int walk(struct reader *r,int *predict,unsigned mcus)
{
    unsigned cache=r->word,n=r->available;
    const unsigned char *p=r->p,*end=r->end;
    for(unsigned i=0;i<4*mcus;i++){
        const unsigned component=(i&3)<2?0:(i&3)-1;
        const unsigned short *d=component?dc:dy,*a=component?ac:ay;
        const unsigned short *fast=component?f_ac:f_ay;
        unsigned k=0;
        do {
            if(n<16){
                while(n<=24 && p<end){
                    unsigned b=*p++;
                    if(b==255 && (p==end || *p++!=0)) return 0;
                    cache=cache*256+b;
                    n+=8;
                }
            }
            unsigned look=n>=16?(cache>>(n-16))&65535:(~((~cache)<<(16-n)))&65535;
            if(k){
                unsigned q=fast[look>>(16-NLOOK)];
                unsigned jump=(q>>5)&127;
                if(q && k+jump<64 && (q&31)<=n){
                    n-=q&31;
                    if(q&4096) break;
                    k+=jump;
                    continue;
                }
            }
            const unsigned short *table=k?a:d;
            unsigned v=table[look>>8];
            if(v&32768)v=table[(v-32768)+(look&255)];
            unsigned bits=(v>>5)&15,need=(v&31)+bits;
            if(!v)return 0;
            if(need>n){
                while(n<need && p<end){
                    unsigned b=*p++;
                    if(b==255 && (p==end || *p++!=0)) return 0;
                    cache=cache*256+b;n+=8;
                }
                if(n<need)return 0;
            }
            n-=need;
            if(k){
                if(!(v>>9)) break;
                k+=v>>9;
                if(k>64)return 0;
            }else{
                unsigned mask=(1u<<bits)-1u;
                unsigned mag=(cache>>n)&mask;
                int delta=mag;
                if(mag*2<mask)delta-=(int)mask;
                int value=predict[component]+delta;
                if(value < -1024 || value>1023)return 0;
                predict[component]=value;
                ++k;
            }
        }while(k<64);
    }
    /* Trim lookahead to at most one partly consumed byte. Undo byte
     * stuffing only for already validated input traversed by this call. */
    while(n>=8 && p>r->p){
        --p;
        if(*p==0 && p>r->p && p[-1]==255)--p;
        cache>>=8;n-=8;
    }
    r->p=p;r->word=cache;r->available=r->pending=n;
    return 1;
}

static int copy_tail(struct reader prev,struct reader next,struct stitch *w)
{
    if(prev.p>=next.p || prev.available>23 || next.available>=8)return 0;
    unsigned b=(w->word<<prev.available)|(prev.word&((1u<<prev.available)-1));
    unsigned n=w->bits+prev.available;
    while(n>=8){
        n-=8;
        unsigned x=(b>>n)&255;
        if(!byte(w,x) || (x==255 && !byte(w,0)))return 0;
    }
    const unsigned char *last=next.p-1;
    if(!*last && last>prev.p && last[-1]==255)--last;
    for(const unsigned char *p=prev.p;p<last;){
        unsigned x=*p++;
        p+=x==255; /* walk already checked stuffing and absence of markers */
        b=b*256+x;
        unsigned y=(b>>n)&255;
        if(!byte(w,y)||(y==255 && !byte(w,0)))return 0;
    }
    w->bits=n;w->word=b;
    return put(w,*last>>next.available,8-next.available);
}

static struct reader input;
static int base_dc[3];
static struct stitch generated;

int begin39(const unsigned char *p,unsigned n,st_sink cb) {
    input=(struct reader){p,p+n,0,0,0};
    for(int i=0;i<3;i++)base_dc[i]=0;
    generated.sink=cb;
    return 1;
}
int band39(unsigned rows,unsigned fast) {
    if(!rows || rows>96 || rows%8)return 0;
    struct stitch *w=&generated;
    struct reader *r=&input;
    int *pred=base_dc;
    w->word=w->bits=w->pos=0;
    w->dc[0]=w->dc[1]=w->dc[2]=0;
    unsigned mcus=324*(rows/8);
    for(unsigned m=0;m<(fast?1:mcus);m++){
        if(!block(r,w,pred,0,!m)||!block(r,w,pred,0,0)||
           !block(r,w,pred+1,1,!m)||!block(r,w,pred+2,2,!m)) return 0;
    }
    if(!drain(r,w))return 0;
    if(fast){
        struct reader start=*r;
        if(!walk(r,pred,mcus-1)||!copy_tail(start,*r,w))return 0;
    }
    return put(w,255,(8-w->bits)&7)&&flush(w);
}
int end39(void) {
    if(input.p!=input.end || input.available>=8)return 0;
    unsigned mask=(1u<<input.available)-1;
    return !(input.word&mask) || (input.word&mask)==mask;
}
