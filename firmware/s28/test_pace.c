/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <stdio.h>
#include "src/lab/pace.h"
int main(void)
{
    unsigned start=0xfffff671u;
    struct lab_pacer p;
    for (int mode=0; mode<5; ++mode) {
        lab_pace_reset(&p,start);
        unsigned forced=0,credits=0,prev=0,old=start;
        for (unsigned t=1;t<=48000;t++) {
            unsigned io=mode==4 ? t%110==0?50000:0 : mode==1?9999:mode==0?0:10000;
            int state=lab_pace(&p,start+t,io,mode!=3);
            assert((state!=LAB_KEEP)==(t%480==0));
            if (state==LAB_CREDIT) {assert(!prev);prev=1;++credits;}
            if (state==LAB_SLEEP) {prev=0;++forced;old=start+t;}
            assert((start+t)-old<960);
        }
        assert((mode==2 || mode==4)?(credits==50 && forced==50):(credits==0 && forced==100));
    }
    lab_pace_reset(&p,start);
    assert(lab_pace(&p,start+960,10000,1)==LAB_SLEEP);
    assert(lab_pace(&p,start+1440,10000,0)==LAB_SLEEP);
    assert(lab_pace(&p,start+1920,0,1)==LAB_SLEEP);
    for(unsigned mask=0; mask<32; ++mask) {
        unsigned size=(mask&4)?128:127;
        unsigned v=lab_settled_size(mask&1,(mask&2)?2:1,size,(mask&8)?160:159,mask&16);
        assert(v==(mask==15?128:0));
    }
    puts("PASS 240000 scheduling ticks, wrap, one-credit cap, foreground, 32 sealed size cases");
}
