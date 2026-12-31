        /* The second full-size JPEG is a separate pass. Only a witnessed
         * lower-half source transition in the first pass qualifies.
         * Read the actual R28 mirror twice, never the calculated address. */
        if (st35.pending || (p35.flags&32u)) return;
        if (p35.fail & (1u|2u|16u|32u)) {st35.pending=1;return;}
        if ((st35.active_tick && d5.ticks-st35.active_tick>12u) ||
            (p35.tick[0] && d5.ticks-p35.tick[0]>110u)) {st35.pending=1;return;}
        st35.active_tick=d5.ticks;
        p35.flags|=1;
        if (p35.mask[0]!=255u) {s35_grid(0,rd,22,q->route);return;}
        if (p35.mask[1]==255u) return;
        unsigned next=s35_ram(shamem_read(rd+8),17915904);
        if (!next || next==st35.src[0]) return;
        if (next-st35.src[0]!=17915904u) {p35.fail|=16;st35.pending=1;return;}
        p35.flags|=2;
        s35_grid(1,rd,22,q->route);
