/* SPDX-License-Identifier: GPL-2.0-or-later
 * Passive S33 window for an explicit, Test+ SDK handoff. 700D.115 only.
 * No direct DMA operations, pointers, pixels, filesystem, heap or events.
 * Only the timer callback writes samples. Readers see a completed epoch. */
#ifndef SL_HOST_TEST
#include "timer.h"
#include "edmac.h"
#endif
#define D5_ITEM 0x81200532u
#define D5_ROWS 24u
#define D5_TICKS 5000u
#define D5_PERIOD 1000u
#define D5_FENCE() __asm__ volatile("":::"memory")
struct d5_row {
    unsigned tick, count, state, route;
    unsigned rn, rb, ra, wn, wb, wa;
};
struct d5_log {
    unsigned magic,seq,period,reason;
    unsigned ticks,clock,unstable,odd;
    unsigned rd13,wr20,rd25,wr18;
    unsigned rows,drops,total_us,peak_us;
    unsigned rd28,wr22,wr21,triple;
    struct d5_row row[D5_ROWS];
};
static struct d5_log d5;
static volatile unsigned d5_active;
static unsigned d5_epoch;
static inline unsigned d5_clock(void) {return MEM(0xC0400008)&2u;}
static inline unsigned d5_bits(unsigned c) {return shamem_read(c)&255u;}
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
static void __attribute__((target("thumb"))) d5_sample(unsigned r,unsigned w,unsigned state)
{
    unsigned rd=r==13?0xc0f04d00:(r==28?0xc0f26c00:0xc0f26900);
    unsigned wr=0xc0f26000+((w-16)<<8);
    unsigned route=d5_route(w);
    unsigned rn=shamem_read(rd+12),rb=shamem_read(rd+16),ra=shamem_read(rd+20);
    unsigned wn=shamem_read(wr+12),wb=shamem_read(wr+16),wa=shamem_read(wr+20);
    if (!d5_clock() || state!=d5_state(r,w) || !d5_clock() || route!=d5_route(w)) {++d5.unstable;return;}
    unsigned flags=(w<<16)|(r<<8)|state;
    for (unsigned j=d5.rows;j;j--) {
        struct d5_row *q=&d5.row[j-1];
        if (q->state==flags && q->route==route &&
            q->rn==rn && q->rb==rb && q->ra==ra && q->wn==wn && q->wb==wb && q->wa==wa)
        {q->tick=(q->tick&65535u)|(d5.ticks<<16);++q->count;return;}
    }
    if (d5.rows==D5_ROWS) {++d5.drops;return;}
    struct d5_row *q=&d5.row[d5.rows++];
    q->tick=d5.ticks|(d5.ticks<<16);q->count=1;q->state=flags;q->route=route;
    q->rn=rn;q->rb=rb;q->ra=ra;q->wn=wn;q->wb=wb;q->wa=wa;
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
    }
    unsigned us=(GET_DIGIC_TIMER()-start)&0xfffffu;
    if (us>d5.peak_us) d5.peak_us=us;
    d5.total_us+=us;
    if (us>350 || (d5.ticks>=64 && d5.total_us>d5.ticks*60u)) {d5_stop(3);return;}
    if (d5.ticks>=D5_TICKS) {d5_stop(1);return;}
    if (SetHPTimerAfterNow(D5_PERIOD,d5_irq,d5_over,arg)&1) d5_stop(4);
}
static int d5_begin(unsigned seq)
{
    if (!seq || d5_active || rs_lab!=3 || !rs_keep || sl_keep!=2 || sl_access!=2) return 0;
    memset(&d5,0,sizeof(d5));
    d5.magic=0x3333504au;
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
    if (d5_active || !d5.reason || !d5.seq || token!=d5_epoch ||
        rs_lab!=3 || off || n!=sizeof(d5)) return 0;
    D5_FENCE();
    memcpy(dest,&d5,sizeof(d5));
    return 1;
}
