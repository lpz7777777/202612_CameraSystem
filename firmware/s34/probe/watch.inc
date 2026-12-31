/* SPDX-License-Identifier: GPL-2.0-or-later
 * Passive S34 window for an explicit, Test+ SDK handoff. 700D.115 only.
 * No direct DMA operations, pointers, pixels, filesystem, heap or events.
 * Only the timer callback writes samples. Readers see a completed epoch. */
#ifndef SL_HOST_TEST
#include "timer.h"
#include "edmac.h"
#endif
#define D5_ITEM 0x81200532u
#define D5_TICKS 5000u
#define D5_PERIOD 1000u
#define D5_FENCE() __asm__ volatile("":::"memory")
#define d5 (studio_tables->s34.report.dma)
#define D5_PREVIOUS (studio_tables->s34.report.route7)
static volatile unsigned d5_active;
static unsigned d5_epoch;
static inline unsigned d5_clock(void) {return MEM(0xC0400008)&2u;}
static inline unsigned d5_bits(unsigned c) {unsigned v=shamem_read(c);return v<255?v:255;}
static inline unsigned d5_state(unsigned r,unsigned w)
{
    unsigned a=edmac_get_state(r), b=edmac_get_state(w);
    return (a|b)>1?4:a|(b<<1);
}
static inline unsigned d5_route(unsigned w)
{
    return d5_bits(0xc0f0502c)|(d5_bits(0xc0f05034)<<8)|
           (d5_bits(0xc0f05038)<<16)|(d5_bits(0xc0f05200+4*(w-17))<<24);
}
/* Channel 25 is index 7. The first observation of an already-selected
 * link is not an edge. Reset history across clock gaps. A more recent
 * transition is evidence, never proof, of which stale mirror is live. */
static void d5_history(void)
{
    unsigned links=d5_bits(0xc0f0502c)|(d5_bits(0xc0f05034)<<8)|(d5_bits(0xc0f05038)<<16);
    unsigned prev=D5_PREVIOUS;
    if (!d5_clock()) {D5_PREVIOUS=0;return;}
    ++d5.samples7;
    for (unsigned i=0;i<3;i++) {
        unsigned v=(links>>(8*i))&255;
        if (!prev || v!=7) d5.last7[i]=0;
        else if (((prev>>(8*i))&255)!=7) {d5.last7[i]=d5.ticks;++d5.changes7[i];}
    }
    D5_PREVIOUS=links|0x1000000u;
}
static void __attribute__((target("thumb"))) d5_detail_read(unsigned pos,unsigned ch,unsigned base,unsigned flags)
{
    if (d5.details&(1u<<pos)) return;
    struct d5_detail *s=&d5.detail[pos];
    s->channel=ch;s->tick=d5.ticks;s->flags=flags;
    for(unsigned k=0;k<5;k++) s->off[k]=shamem_read(base+24+4*k);
}
static void __attribute__((target("thumb"))) d5_sample(unsigned r,unsigned w,unsigned state)
{
    unsigned rd=r==13?0xc0f04d00:(r==28?0xc0f26c00:0xc0f26900);
    unsigned wr=0xc0f26000+((w-16)<<8);
    unsigned route=d5_route(w);
    unsigned active=state&1,write=state&2;
    unsigned rn=active?shamem_read(rd+12):0,rb=active?shamem_read(rd+16):0,ra=active?shamem_read(rd+20):0;
    unsigned wn=write?shamem_read(wr+12):0,wb=write?shamem_read(wr+16):0,wa=write?shamem_read(wr+20):0;
    unsigned rf=active?shamem_read(rd+4):0,wf=write?shamem_read(wr+4):0;
    unsigned details=0;
    if (state==3 && (route&255)==10 && rn==0x00d70008 && rb==0x00070480 && ra==rb) {
        if (w==22 && (route>>24)==5) details=3;
        if (w==21 && (route>>24)==3) details=4;
    }
    if (state==3 && w==18 && ((route>>8)&255)==7 && (route>>24)==3) details=24;
    details&=~d5.details;
    if (details&1) d5_detail_read(0,28,rd,rf);
    if (details&2) d5_detail_read(1,22,wr,wf);
    if (details&4) d5_detail_read(2,21,wr,wf);
    if (details&8) d5_detail_read(3,25,rd,rf);
    if (details&16) d5_detail_read(4,18,wr,wf);
    if (!d5_clock() || state!=d5_state(r,w) || !d5_clock() || route!=d5_route(w) ||
        (details && (rn!=shamem_read(rd+12) || rb!=shamem_read(rd+16) || ra!=shamem_read(rd+20) ||
            wn!=shamem_read(wr+12) || wb!=shamem_read(wr+16) || wa!=shamem_read(wr+20) ||
            rf!=shamem_read(rd+4) || wf!=shamem_read(wr+4)))) {
        for (unsigned j=0;j<5;j++) if (details&(1u<<j)) {
            struct d5_detail *s=&d5.detail[j];
            s->tick=s->channel=s->flags=0;
            for(unsigned k=0;k<5;k++) s->off[k]=0;
        }
        ++d5.unstable;return;
    }
    d5.details|=details;
    unsigned flags=(w<<16)|(r<<8)|state;
    unsigned group=w==22?0:w==21?1:w==20?2:3;
    static const unsigned char limits[]={0,16,26,32,56};
    unsigned lo=limits[group],hi=limits[group+1],last=0;
    if (r==25 && active)
        for(unsigned i=0;i<3;i++) if (d5.last7[i] && ((route>>(8*i))&255)==7) {
            unsigned t=d5.last7[i];
            if(t>(last&65535)) last=t|(1u<<(16+i));
            else if(t==(last&65535)) last|=1u<<(16+i);
        }
    /* Ignore a stale endpoint while its partner is active. Reserve the
     * tail of each group for concurrent transfers. */
    if (!active) route&=0xff000000;
    if (!write) route&=0x00ffffff;
    unsigned j=lo;
    for (;j<hi;j++) {
        struct d5_row *q=&d5.row[j];
        if (!q->count) break;
        if (q->state==flags && q->route==route && q->last7==last && q->rflags==rf && q->wflags==wf &&
            q->rn==rn && q->rb==rb && q->ra==ra && q->wn==wn && q->wb==wb && q->wa==wa)
        {q->tick=(q->tick&65535u)|(d5.ticks<<16);++q->count;return;}
    }
    if (j==hi || (state!=3 && j>=hi-(hi-lo)/4)) {++d5.group_loss[group];++d5.drops;return;}
    struct d5_row *q=&d5.row[j];
    ++d5.rows;
    q->tick=d5.ticks|(d5.ticks<<16);q->count=1;q->state=flags;q->route=route;
    q->rn=rn;q->rb=rb;q->ra=ra;q->wn=wn;q->wb=wb;q->wa=wa;
    q->rflags=rf;q->wflags=wf;q->last7=last;
}
static void d5_stop(unsigned reason)
{
    d5.reason=reason;
    D5_FENCE();
    d5_active=0;
}
static void d5_over(int expiry,void *arg)
{
    if (d5_active && (uintptr_t)arg==d5_active) d5_stop(4);
}
static void d5_irq(int expiry,void *arg)
{
    unsigned start=GET_DIGIC_TIMER();
    if (!d5_active || (uintptr_t)arg!=d5_active) return;
    if (ml_shutdown_requested || sl_epoch!=d5_epoch || sl_access!=2 || rs_lab!=3 ||
        lv || RECORDING || sensor_cleaning) {d5_stop(2);return;}
    ++d5.ticks;
    if (d5_clock()) {
        ++d5.clock;
        d5_history();
        if (!d5_clock()) {D5_PREVIOUS=0;goto done;}
        unsigned a=d5_state(13,20),b=d5_state(25,18);
        unsigned c=d5_state(28,22),e=edmac_get_state(21);
        if (((a|b|c)&4) || e>1) ++d5.odd;
        if (c&1) ++d5.rd28;
        if (c&2) ++d5.wr22;
        if (e==1) ++d5.wr21;
        if (e==1 && c==3) ++d5.triple;
        if (c && c<4 && d5_clock()) d5_sample(28,22,c);
        if (e==1 && c<4 && d5_clock()) d5_sample(28,21,2|(c&1));
        if (a&1) ++d5.rd13;
        if (a&2) ++d5.wr20;
        if (b&1) ++d5.rd25;
        if (b&2) ++d5.wr18;
        if (a && a<4 && d5_clock()) d5_sample(13,20,a);
        if (b && b<4 && d5_clock()) d5_sample(25,18,b);
    } else D5_PREVIOUS=0;
done: ;
    unsigned us=(GET_DIGIC_TIMER()-start)&0xfffffu;
    if (us>d5.peak_us) d5.peak_us=us;
    d5.total_us+=us;
    if (us>350 || (d5.ticks>=64 && d5.total_us>d5.ticks*60u)) {d5_stop(3);return;}
    if (d5.ticks>=D5_TICKS) {d5_stop(1);return;}
    if (SetHPTimerAfterNow(D5_PERIOD,d5_irq,d5_over,arg)&1) d5_stop(4);
}
static int d5_begin(unsigned seq)
{
    if (!studio_tables || !seq || d5_active || rs_lab!=3 || !rs_keep || sl_keep!=2 || sl_access!=2) return 0;
    D5_PREVIOUS=0;
    memset(&d5,0,sizeof(d5));
    d5.magic=0x3433504au;
    d5.seq=seq;
    d5.period=D5_PERIOD;
    d5_epoch=sl_epoch;
    D5_FENCE();
    d5_active=seq;
    if (SetHPTimerAfterNow(D5_PERIOD,d5_irq,d5_over,(void *)(uintptr_t)seq)&1)
        {d5_stop(4);return 0;}
    return 1;
}
static int d5_read(void *dest,unsigned off,unsigned n,unsigned token)
{
    if (!studio_tables || d5_active || !d5.reason || !d5.seq || token!=d5_epoch ||
        rs_lab!=3 || off || n!=sizeof(d5)) return 0;
    D5_FENCE();
    memcpy(dest,&d5,sizeof(d5));
    return 1;
}
