/* Exercise the device capture and binary format with synthetic signal traces. */
#include <stdio.h>
#include <assert.h>
#include <stdint.h>
#include <string.h>
static unsigned clk, st, reads, src3, src5, src6, dst18, dst20, flip, state_reads;
static unsigned jp_clock(void) { return clk; }
static unsigned jp_active(unsigned c)
{
    assert(clk);
    state_reads++;
    if(flip && state_reads==5) return 0;
    return c==25? st&1: c==18? (st>>1)&1:c==13? (st>>2)&1: (st>>3)&3;
}
static unsigned jp_link(unsigned c)
{
    assert(clk);reads++;
    return c==3?src3:c==5?src5:c==6?src6:c==18?dst18:dst20;
}
static unsigned jp_dim(unsigned c,unsigned off)
{
    assert(clk);reads++;
    assert(c==25 || c==13 || c==18 || c==20);
    return off==16?(31u<<16)|10368:0;
}
#include "jpwatch/record.h"
static struct jp_buf a;
static void test(int which, const char *name)
{
    memset(&a,0,sizeof(a));
    struct jp_run run={.p=&a};
    struct jp_head *h=&a.h;
    h->tag=JP_TAG;h->version=JP_VERSION;h->period_us=JP_US;h->mode=1;
    h->limit=JP_LIMIT;h->row_limit=JP_ROWS;h->mark_limit=JP_MARKS;
    h->start_ms=0xfffffff0u;
    jp_mark(&a,h->start_ms,0,0);
    unsigned i=0;
    reads=0;
    while (!h->reason) {
        clk=which && i%17!=0;
        st=which==1?(i&1):which==2?15:which==3?16:0;
        src3=5;src5=7;src6=3;dst18=3;dst20=5;flip=0;
        if (which==2) {
            clk=1;
            if (i>=20) {src5=5;src3=7;dst18=5;dst20=3;}
            if (i>=40) {src3=7;src5=7;}
            if (i>=60) {src3=3;src5=2;src6=7;dst18=6;st=3;}
            if (i>=80) {src5=7;src6=2;dst18=3;st=1;}
            if (i>=100) {st=2;}
            if (i>=120) {st=1;flip=1;}
            if (i>=160) {clk=0;st=0;}
        }
        state_reads=0;
        h->reason=jp_sample(&run,(1048500u+i*2000u)&JP_TIMER_MASK);
        if (++i < 240 && which==2) jp_mark(&a,h->start_ms+i*2,1,24);
        assert(i<=JP_LIMIT);
    }
    assert(h->last_us==2000*(h->ticks-1));
    assert(h->reads*17==reads);
    h->span_ms=h->ticks*2;
    if (!which) assert(!reads && !h->on && h->reason==JP_TIME);
    if (which==1) assert(h->n==JP_ROWS && h->reason==JP_FULL);
    if (which==2) assert(h->marks==JP_MARKS && h->missed==112 && h->reason==JP_TIME);
    if (which==3) assert(h->reason==JP_SLOW && h->odd==4);
    h->size=jp_bytes(&a);
    h->sum=jp_sum(&a);
    FILE *f=fopen(name,"wb");assert(f);
    assert(fwrite(&a,1,h->size,f)==h->size);
    fclose(f);
    printf("PASS synthetic %d, %u ticks, %u rows, %u reads\n",which,h->ticks,h->n,reads);
}
int main(void)
{
    test(0,"clock.bin");test(1,"full.bin");test(2,"mixed.bin");test(3,"odd.bin");
    return 0;
}
