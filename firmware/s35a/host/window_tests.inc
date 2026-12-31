    /* Inject only synthetic address values. No pointers are dereferenced. */
    const unsigned half=17915904u, base=0x03000000u;
    struct d5_row r={.state=0x161c03,.route=0x0507070a,.rn=0xd70008,.rb=0x70480,.ra=0x70480,.rflags=0x20040000,.wflags=0x20000001};
    struct d5_row thumb=r;
    thumb.rn=thumb.ra=0;thumb.rb=0x01e50168u;
    #define TAP() s35_tap(&r,0xc0f26c00)
    #define BEGIN(count) do { \
        memset(&p35,0,64);p35.seq=h33_armed; \
        memset(p35.yuv,0,sizeof(p35.yuv));memset(p35.ref,0,sizeof(p35.ref)); \
        memset(st35.src,0,sizeof(st35.src));st35.active_tick=st35.pending=0; \
        mock_addr=base;flip_read=mock_reads=0;d5.ticks=100; \
        for(unsigned k=0;k<(unsigned)(count);k++) {d5.ticks++;TAP();} \
        assert(mock_reads==16u*(count)); \
    } while(0)
    s35_ref(104,ref);
    assert(!p35.refmask[0] && !p35.ref[0][0][0]);
    struct s35_pixels blank;
    p35.flags=1;
    assert(s35_read(&blank,0,sizeof(blank),rs_seq) && !blank.flags && !blank.refmask[0]);
    p35.flags=0;
    mock_addr=0xff020000;TAP();
    assert(!mock_reads && !p35.mask[0] && (p35.fail&1));
    mock_addr=base;TAP();assert(!mock_reads && st35.pending);
    memset(st35.src,0,sizeof(st35.src));st35.active_tick=st35.pending=0;
    p35.fail=0;
    mock_addr=base;mock_mutate=1;TAP();mock_mutate=0;
    assert(!p35.mask[0] && !p35.yuv[0] && (p35.fail&32) && mock_reads==16);
    TAP();assert(mock_reads==16 && st35.pending);
    for(unsigned n=1;n<=7;n++) {
        BEGIN(n);mock_addr=base+half;
        for(unsigned j=0;j<8;j++) {d5.ticks++;TAP();}
        assert(mock_reads==16*n && p35.mask[0]==(1u<<n)-1 && !p35.mask[1]);
    }
    BEGIN(8);
    d5.ticks++;s35_tap(&thumb,0xc0f26c00);
    mock_addr=base+half;d5.ticks++;TAP();
    assert(mock_reads==128 && !p35.mask[1]);
    BEGIN(8);
    mock_addr=base+half;d5.ticks+=13;TAP();
    assert(mock_reads==128 && st35.pending && !p35.mask[1]);
    d5.ticks++;TAP();assert(mock_reads==128 && !p35.mask[1]);
    BEGIN(8);
    mock_addr=base+half;d5.ticks+=12;TAP();
    assert(mock_reads==144 && p35.mask[1]==1);
    BEGIN(8);
    for(unsigned i=109;i<=210;i++) {d5.ticks=i;TAP();}
    assert(p35.tick[0]==101 && !p35.mask[1] && mock_reads==128);
    mock_addr=base+half;d5.ticks++;TAP();
    assert(p35.tick[1]==211 && mock_reads==144 && p35.mask[1]==1);
    d5.ticks++;TAP();assert(st35.pending && mock_reads==144 && p35.mask[1]==1);
    for(unsigned i=0;i<2;i++) {
        BEGIN(8);
        mock_addr=base+half+(i?4u:-4u);d5.ticks++;TAP();
        assert(st35.pending && (p35.fail&16) && !p35.mask[1] && mock_reads==128);
        mock_addr=base+half;d5.ticks++;TAP();
        assert(!p35.mask[1] && mock_reads==128);
    }
    /* R28 flips between the qualification and the read, or between the
     * read and its validation. The latter must erase every sampled word. */
    for(unsigned i=2;i<=3;i++) {
        BEGIN(8);mock_addr=base+half;
        addr_reads=0;flip_read=i;d5.ticks++;TAP();flip_read=0;
        assert(mock_reads==(i==2?128u:144u) && !p35.mask[1]);
        assert(p35.fail&(i==2?16u:32u));
        for(unsigned k=64;k<128;k++)assert(!p35.yuv[k]);
        d5.ticks++;TAP();assert(st35.pending && !p35.mask[1]);
    }
    puts("PASS DCF exclusion, incomplete upper 1..7, gap 12/13, span 110/111, address +/-4, source change before/after read");
    BEGIN(8);
    assert(p35.mask[0]==255 && p35.yuv[0]==0x43000000+104*10368+640);
    mock_addr=0x40000000u+base;d5.ticks++;TAP();assert(mock_reads==128);
    mock_addr+=half;
    for(unsigned k=0;k<8;k++) {d5.ticks++;TAP();}
    assert(mock_reads==256 && !p35.fail && p35.mask[1]==255);
    assert(p35.yuv[127]==0x43000000u+half+(104+7*216)*10368+640+7*1280);
    unsigned armed=h33_armed;h33_armed=0;s35_ref(104,ref);
    h33_armed=armed+1;s35_ref(104,ref);h33_armed=armed;
    lab_job_done++;s35_ref(104,ref);lab_job_done--;
    assert(!p35.refmask[0]);
    for(unsigned y=0;y<=3456;y++) s35_ref(y,ref);
    assert(p35.refmask[0]==65535 && p35.refmask[1]==65535);
    assert(p35.ref[0][127][0]==(unsigned char)(3*(320+640*7)));
    assert(p35.ref[1][0][0]==(unsigned char)(321*3));
    puts("PASS reference requires a matched grant, job, and sampled grid; 3456 RGB rows");
    #undef BEGIN
    #undef TAP
    mock_addr=0x06000000;
