/* SPDX-License-Identifier: GPL-2.0-or-later
 * 700D 1.1.5. Owned, one-shot preview of the complete ten-stock pipeline.
 * All buffers that a hardware engine could see outlive its callbacks. */
#include <stdint.h>
#include <string.h>
#include "band.h"
#include "../s11/color/color.h"
typedef struct session39 S;
typedef unsigned char byte;
typedef void (*life)(void);
typedef unsigned (*claim)(void);
typedef void (*release)(unsigned);
typedef void (*notify)(struct event39 *,unsigned);
typedef unsigned (*submit)(unsigned,unsigned *,notify,struct event39 *);
#define PLAY 0x27e4cu
#define REF 0x38facu
#define AUX 0x431b4u
#define FENCE() __asm__ volatile("":::"memory")
#define PTR(a) ((unsigned)(uintptr_t)(a))
#ifndef BAND_HOST
#define RAM(a) (*(volatile const unsigned *)(uintptr_t)(a))
#define FN(a,t) ((t)(uintptr_t)(a))
#else
#include "host/mock.h"
#endif

static int safe(S *s,int held)
{
    unsigned m=s->api.small();
    if(m<s->r.minimum) s->r.minimum=m;
    return !RAM(PLAY+8) && RAM(PLAY+28)==1 && RAM(PLAY+32)==(held==1) &&
        RAM(PLAY+44)==(held<0?65536u:0u) && RAM(REF)==(held>=0) &&
        RAM(PLAY+12) && RAM(PLAY+16) && RAM(PLAY+20) && RAM(PLAY+24) && RAM(PLAY+40) &&
        m>=20480 && s->api.safe();
}
static int clear(S *s)
{
    s->r.blocker=10;
    if(RAM(AUX+44)) return 0;
    for(unsigned i=0;i<9;i++) if(RAM(AUX+i*4)!=7){s->r.blocker=i+1;return 0;}
    s->r.blocker=0;
    return 1;
}
static unsigned guards(S *s)
{
    for(unsigned i=0;i<s->r.allocs;i++){
        struct addr39 *b=&s->slab[i];
        byte *a[]={b->src-G39,b->dst-G39,b->dst+(i?CAP39:Y39)};
        for(unsigned j=0;j<3;j++) for(unsigned k=0;k<G39;k++)
            if(a[j][k]!=0xa5) return s->r.guard=i*3+j+1;
    }
    return 0;
}
#define ENC_BYTES (P39+CAP39+3*G39)
_Static_assert(2*ENC_BYTES+255u<=1048000,"no shoot allocation probe");
_Static_assert(!(ENC_BYTES%256u),"alignment");
static int pages(S *s)
{
    /* One decoding region. Six pairs of independent encoding regions.
       A pair shares only CPU allocation metadata. */
    for(unsigned i=0;i<=C39;){
        unsigned group=i?2:1, span=i?ENC_BYTES:IN39+Y39+3*G39;
        if(!safe(s,-1)) return 20;
        byte *p=s->api.alloc(group*span+255,1);
        if(!p) return 21;
        p=(byte *)(((uintptr_t)p+255)&~(uintptr_t)255);
#ifndef BAND_HOST
        if(PTR(p)<0x40010000u || PTR(p)>0x50000000u-group*span) return 22;
#endif
        for(unsigned k=0;k<group;k++,p+=span,i++){
            memset(p,0xa5,span);
            struct addr39 *b=&s->slab[i];
            b->src=p+G39;
            b->dst=b->src+(i?P39:IN39)+G39;
            b->len=0xffffffffu;
            if(i) memset(b->dst,0,CAP39);
            s->r.allocs++;
        }
    }
    return 0;
}
static void wake(struct event39 *e,unsigned rc)
{
    e->us=e->clock();
    e->status=rc;
    FENCE();
    e->seen++;
}
static int job(S *s,unsigned i,unsigned *args)
{
    struct event39 *e=&s->evt[i];
    e->clock=s->api.clock;
    if(!safe(s,0)) return 10;
    unsigned token=FN(0xff23bb38,claim)();
    if(token!=PLAY+32) return 11;
    unsigned msg=0,t0=s->api.clock();
    if(safe(s,1)){
        s->r.attempts++;
        msg=FN(i?0xff23b6f0:0xff23b660,submit)(token,args,wake,e);
    }
    FN(0xff23bb5c,release)(token);
    if(!msg || (msg&3)) return 12;
    for(unsigned t=0;t<250 && !e->seen;t++) s->api.delay(10);
    if(!e->seen) return 13;
    FENCE();
    s->r.rc[i]=e->status;
    s->r.us[i]=e->us-t0;
    s->r.callbacks+=e->seen;
    FN(0xff23b774,release)(msg);
    s->r.returned++;
    s->api.delay(50);
    if(e->status || e->seen!=1 || s->r.us[i]>2000000) return 14;
    if(!safe(s,0)) return 15;
    return guards(s)?16:0;
}
/* IJG signed UYVY 4:2:2 bridge. The alternating chroma tie break resets
   on each row. In particular, adding 128 before clipping is incorrect. */
static byte limit(int a){return a<0?0:a>255?255:a;}
static void unpack(const byte *p,byte *q)
{
    for(unsigned x=0;x<W39;x+=2,p+=4){
        int u=(signed char)p[0],v=(signed char)p[2];
        int r=(91881*v+32768)>>16,g=(32768-22553*u-46802*v)>>16,b=(116130*u+32768)>>16;
        for(int j=1;j<=3;j+=2){
            int y=p[j];
            *q++=limit(y+r);*q++=limit(y+g);*q++=limit(y+b);
        }
    }
}
static void pack(const byte *p,byte *q)
{
    for(unsigned x=0;x<W39;x+=2,q+=4){
        int u=(x>>1)&1,v=u;
        for(int j=1;j<=3;j+=2,p+=3){
            int r=p[0],g=p[1],b=p[2];
            q[j]=(19595*r+38470*g+7471*b+32768)>>16;
            u+=(8421375-11058*r-21710*g+32768*b)>>16;
            v+=(8421375+32768*r-27439*g-5329*b)>>16;
        }
        q[0]=(u>>1)^128;q[2]=(v>>1)^128;
    }
}
static int grade(S *s,unsigned bytes)
{
    for(unsigned i=1;i<=10;i++){
        if(!safe(s,0)) return 31;
        unsigned len=0;
        void *lut=s->api.lut(i,&len);
        if(!lut) return 32;
        unsigned t=s->api.clock();
        int ok=film_init(s->work,bytes,lut,len,i,W39,3456);
        for(unsigned y=0;y<51 && ok;y++){
            if(!(y&7) && !safe(s,0)){ok=0;break;}
            unpack(s->slab[0].dst+y*W39*2,s->rgb);
            int r=film_row(s->work,s->rgb,s->rgb);
            if(r!=(y>=43)){ok=0;break;}
            if(r==1) pack(s->rgb,s->slab[i].src+(y-43)*W39*2);
        }
        s->r.color[i-1]=s->api.clock()-t;
        s->api.drop(lut);
        if(!ok) return 33;
        s->r.graded++;
    }
    for(unsigned i=11;i<=C39;i++) memcpy(s->slab[i].src,s->slab[8].src,P39);
    return 0;
}
static int run(S *s)
{
    s->r.phase=1;
    s->r.small=s->r.minimum=s->api.small();
    s->r.heap=s->api.heap();
    s->r.before=RAM(PLAY+44);
    if(!safe(s,-1)) return 1;
    s->api.delay(60);
    if(!safe(s,-1) || !clear(s)) return 2;
    int rc=pages(s);
    if(rc) return rc;
    unsigned bytes=film_workspace(W39,3456);
    if(!bytes || bytes>1048000) return 23;
    s->work=s->api.alloc(bytes,0);
    s->rgb=s->api.alloc(W39*3,0);
    if(!s->work || !s->rgb || !safe(s,-1)) return 24;
    struct addr39 *d=&s->slab[0];
    if(!s->api.read(d->src) || guards(s)) return 25;
    s->suite=s->api.suite(d->src,IN39);
    if(!s->suite || s->suite[1]!=IN39 || s->suite[2]!=1) return 5;
    s->r.available=s->api.heap();
    if(!safe(s,-1) || !clear(s)) return 6;
    FN(0xff3fb664,life)();
    s->r.acquired=RAM(REF);
    if(s->r.acquired!=1) return 7;
    for(unsigned t=0;t<100 && RAM(PLAY+44) && RAM(REF)==1;t++) s->api.delay(10);
    s->api.delay(30);
    if(!safe(s,0) || !clear(s)) return 8;
    s->r.phase=2;
    unsigned dec[]={PTR(s->suite),JPG39,W39,H39,1,PTR(d->dst),W39,0,0,W39,H39,1,1,1,1,1,1};
    rc=job(s,0,dec);
    if(rc) return rc;
    /* A paused decoder may report success but leave the surface untouched. */
    for(unsigned y=0;y<H39;y++){
        unsigned diff=0;
        for(unsigned x=0;x<W39*2;x++) diff+=d->dst[y*W39*2+x]!=0xa5;
        if(diff<W39) return 17;
    }
    s->r.decoded=1;s->r.phase=3;
    rc=grade(s,bytes);
    if(rc) return rc;
    s->api.dispose(s->work);s->work=0;
    s->api.dispose(s->rgb);s->rgb=0;
    s->r.phase=4;
    for(unsigned i=1;i<=C39;i++){
        struct addr39 *b=&s->slab[i];
        unsigned enc[]={1,PTR(b->src),W39,0,0,W39,8,1,1,8,8,PTR(b->dst),CAP39,i>10?i-10:0,2,PTR(&b->len)};
        rc=job(s,i,enc);
        if(rc) return rc+60;
        unsigned n=s->r.length[i-1]=b->len;
        if(n<591 || n>=CAP39) return 37;
        byte *p=b->dst;
        if(p[0]!=255 || p[1]!=216 || p[n-2]!=255 || p[n-1]!=217) return 38;
        s->r.encoded++;
    }
    s->r.phase=5;
    s->api.delay(80);
    if(!safe(s,0) || guards(s)) return 39;
    for(unsigned i=0;i<=C39;i++)
        if(s->evt[i].seen!=1 || (i && s->slab[i].len!=s->r.length[i-1])) return 39;
    s->r.phase=6;
    return 0;
}
void s39_run(void *opaque)
{
    S *s=opaque;
    unsigned rc=s->r.fail=run(s);
    /* Never drop Canon's service reference on ambiguous ownership. */
    if(s->r.acquired==1 && s->r.attempts==s->r.returned && s->r.callbacks==s->r.returned &&
       (!rc || rc==17 || rc==32 || rc==33 || rc==37 || rc==38) &&
       !s->r.guard && safe(s,0) && clear(s)){
        FN(0xff3fb680,life)();
        s->r.released=1;
        s->api.delay(60);
    }
    s->r.owner=RAM(REF);
    s->r.after=RAM(PLAY+44);
    s->r.final=RAM(PLAY+8)|RAM(PLAY+32);
    if(!rc && (!s->r.released || s->r.owner || s->r.after!=65536 || s->r.final || guards(s)))
        s->r.fail=42;
}
