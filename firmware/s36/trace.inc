/* SPDX-License-Identifier: GPL-2.0-or-later
 * Fixed 700D.115 RAM mirrors identified in the OEM register/unregister paths.
 * Never follow a pointer, touch JP registers, or return a memory address.
 * Edges are ordered samples, NOT a quiescence or IRQ-delivery guarantee. */
#define S36_ITEM 0x81200536u
#define trace36 (st35.trace)
#ifndef SL_HOST_TEST
#define RAM36(a) (*(volatile const unsigned *)(uintptr_t)(a))
#else
#define RAM36(a) mock_ram36(a)
#endif
static void __attribute__((target("thumb"),noinline)) s36_edge(unsigned state)
{
    unsigned a=RAM36(0x31760), b=RAM36(0x31764), c=RAM36(0x31768);
    unsigned end=RAM36(0x3176c);
    if (a==0xff4241fcu && !b && !c && end==0xff4241acu) state|=1u<<7;
    if (a==0xff2c3014u && end==0xff2c3020u) state|=1u<<24;
    if (a==0xff400280u && b==0xff40013cu && c==0xff4000f8u) state|=1u<<8;
    if (RAM36(0x39164)) state|=1u<<9;
    if (RAM36(0x390f4+20)) state|=1u<<10;
    if (RAM36(0x390f4+80)) state|=1u<<11;
    if (RAM36(0x390f4+76)) state|=1u<<12;
    if (RAM36(0x6167c)==0xff400ac8u) state|=1u<<13;
    if (RAM36(0x6175c)==0xff5f3360u) state|=1u<<14;
    if (RAM36(0x39a8c+8)) state|=1u<<15;
    if (RAM36(0x39a8c+12)) state|=1u<<16;
    if (RAM36(0x39a8c+16)) state|=1u<<17;
    if (RAM36(0x7aca8+4)) state|=1u<<18;
    unsigned ctl=RAM36(0x616f4+4);
    if (ctl==0x20000006u) state|=1u<<25;
    if (ctl) state|=1u<<19;
    if (ctl==0x20000003u) state|=1u<<20;
    if (RAM36(0x616f4+8)==0xff5f3360u) state|=1u<<21;
    if (RAM36(0x617b4+4)) state|=1u<<22;
    if (RAM36(0x617b4+8)==0xff5f3360u) state|=1u<<23;
#ifndef SL_HOST_TEST
    if (*(volatile const unsigned char *)0x4b6a4) state|=1u<<26;
    if (*(volatile const unsigned char *)0x4b6d2) state|=1u<<27;
    if (*(volatile const unsigned char *)0x4b6ca) state|=1u<<28;
#endif
    /* Count transitions regardless of the fixed event budget. */
    unsigned idx=trace36.count;
    if (!idx || state!=trace36.last) {
        trace36.last=state;
        if (idx<128) {
            trace36.row[idx][0]=d5.ticks;
            trace36.row[idx][1]=state;
            trace36.count=idx+1;
        } else ++trace36.drops;
    }
}
static int __attribute__((target("thumb"))) s36_read(void *dest,unsigned off,unsigned n,unsigned seq,unsigned token)
{
    if (!studio_tables || d5_active || !d5.reason || !seq || seq!=d5.seq ||
        token!=sl_epoch || token!=d5_epoch || !h34_enabled() || trace36.seq!=seq ||
        off || n!=sizeof(trace36)) return 0;
    D5_FENCE();
    memcpy(dest,&trace36,sizeof(trace36));
    return !d5_active && d5.seq==seq && token==d5_epoch;
}
