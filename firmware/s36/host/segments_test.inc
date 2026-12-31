    struct s36_trace saved36=trace36, out36;
    unsigned save_ticks=d5.ticks;
    for (unsigned i=0;i<9;i++) {
        memset(&trace36,0,sizeof(trace36));
        trace36.seq=d5.seq;
        r.wb=wdim=(87u<<16)|4096;waddr=0x07000000;
        r.wflags=wflag=0x20000001u;
        BEGIN(i?7:0);
        r.wflags=wflag=0x20000003u;
        r.wb=wdim=(6587u<<16)|4096;
        if(i!=1) waddr=0x08000000u;
        if(i==2) waddr=0x80000004u;
        if(i==3) r.wb=wdim=0xffffffffu;
        if(i==4) r.wa=1;
        if(i==5) wflag--;
        if(i==6) wdim++;
        if(i==7) {wreads=0;flip_w=2;}
        d5.ticks++;TAP();
        if(i<7) assert(st35.pending && trace36.reject==1 && !trace36.accept);
        if(i==7) assert(p35.fail==32 && p35.mask[0]==127 && !p35.yuv[56]);
        if(i==8) {
            assert(p35.mask[0]==255 && trace36.change==108 && trace36.accept==1);
            mock_addr=base+half;
            for(unsigned k=0;k<8;k++){d5.ticks++;TAP();}
            assert(!p35.fail && p35.mask[1]==255 && trace36.accept==9);
        }
        flip_w=r.wa=0;
    }
    for (unsigned j=0;j<140;j++) {++d5.ticks;s36_edge(j&1);}
    assert(trace36.count==128 && trace36.drops==12);
    assert(s36_read(&out36,0,sizeof(out36),d5.seq,d5_epoch));
    assert(!s36_read(&out36,0,sizeof(out36),d5.seq,d5_epoch+1));
    assert(!s36_read(&out36,0,sizeof(out36),d5.seq+1,d5_epoch));
    assert(!s36_read(&out36,0,sizeof(out36)-1,d5.seq,d5_epoch));
    assert(!s36_read(&out36,1,sizeof(out36),d5.seq,d5_epoch));
    d5.ticks=save_ticks;trace36=saved36;waddr=wflag=wdim=0;
    for(unsigned y=0;y<=3456;y++) s35_ref(y,ref);
    puts("PASS W22 segments, torn output, zero capacity, address alias, trace overflow, token, sequence, size");
