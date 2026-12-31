/* SPDX-License-Identifier: GPL-2.0-or-later
 * S35 host-only. Command 10 must never reach the mocked Release callback. */
static void capture_key(void) {
    int was=menu_shown;
    menu_shown=1; rs_menu[1].select(NULL,1);menu_shown=was;
}
static void repeated(unsigned result) {
    unsigned seq=rs_seq,prior=rs_last_grant;
    assert(rs_lab==3 && rs_keep==1 && sl_keep==2);
    queue(10);execute(result);
    assert(rs_lab==3 && rs_keep==1 && sl_keep==2 && !shots);
    assert(rs_last_grant==(result==2?(clock_ms?clock_ms:1):prior));
    ASK(7,10,seq,0,SL_INVALID);
}
static void permissions(void) {
    char text[16];
    sl_set_key=41;display=0;menu_shown=0;clock_ms=2000;
    icu_uilock=95;shooting_mode=SHOOTMODE_AV;
    assert(rs_menu[1].select==rs_capture);
    rs_capture_show(0,text);assert(!strcmp(text,"Need Upload+"));
    ASK(7,10,rs_seq,0,SL_DENIED);
    sl_set_mode(2,clock_ms);capture_key();
    assert(!rs_lab && !rs_keep);
    toggle();assert(rs_lab==1);ASK(7,10,rs_seq,0,SL_DENIED);
    toggle();assert(rs_lab==2);
    shutter=1;ASK(7,10,rs_seq,0,SL_BUSY);assert(rs_lab==2);shutter=0;
    unsigned seq=rs_seq;
    request(7,10,seq,0,sl_epoch+1,SL_DENIED);
    ASK(7,10,seq,1,SL_INVALID);assert(rs_lab==2 && rs_seq==seq);
    queue(10);assert(rs_lab==1);execute(2);
    assert(!shots && rs_lab==1 && rs_last_grant==clock_ms);
    ASK(7,10,seq,0,SL_INVALID);ASK(7,10,rs_seq,0,SL_DENIED);
    status();
    toggle();queue(10);assert(rs_lab==1);execute(3);
    assert(!shots && rs_lab==1);
    clock_ms+=12000;
    toggle();queue(10);battery_level_bars=1;execute(3);battery_level_bars=2;
    assert(!shots && rs_lab==1);
    sl_forget();assert(!rs_lab && !sl_keep);
    puts("PASS ID 10 consumed one-shot 2 -> 1, busy before admission preserves grant, wrong token and replay denied");

    sl_keep=1;rs_keep=1;studio_link_boot();assert(!rs_lab && !rs_keep && sl_access==1);
    sl_keep=2;rs_keep=7;studio_link_boot();assert(!rs_lab && !rs_keep && sl_access==2);
    rs_capture(0,1);assert(!rs_keep);
    sl_set_key=42;capture_key();sl_set_key=41;assert(!rs_lab && !rs_keep);
    config_dirty=0;capture_key();
    assert(rs_lab==3 && rs_keep==1 && config_dirty);
    rs_capture_show(0,text);assert(!strcmp(text,"Test+"));
    rs_show(0,text);assert(!strcmp(text,"Test+"));
    rs_lab=0;sl_access=0;studio_link_boot();
    clock_ms+=SL_LEASE_MS+1;
    assert(rs_lab==3 && rs_keep==1 && sl_mode(clock_ms)==2);
    ASK(7,9,rs_seq,0,SL_DENIED);
    repeated(2);status();
    clock_ms+=11999;repeated(3);
    clock_ms++;repeated(2);
    puts("PASS Test+ requires physical SET and Upload+, boot, TTL, lock=95, 11999/12000 ms, repeated 3 -> 3");
}
static void busy_checks(void) {
    clock_ms+=12000;
    int *blocked[]={&shutter,&lv,&LV_PAUSED,&movie,&sensor_cleaning,&lab_running,
        &lab_shooting,&lab_publishing,&studio_film_busy,&RECORDING,&EXT_MONITOR_CONNECTED,&interval};
    for(unsigned i=0;i<sizeof(blocked)/sizeof(*blocked);++i){
        *blocked[i]=1;ASK(7,10,rs_seq,0,SL_BUSY);*blocked[i]=0;
        queue(10);*blocked[i]=1;execute(3);*blocked[i]=0;
    }
    lab_tail=1;ASK(7,10,rs_seq,0,SL_BUSY);lab_tail=0;
    q_review=1;ASK(7,10,rs_seq,0,SL_BUSY);q_review=0;
    sl_rx=1;ASK(7,10,rs_seq,0,SL_BUSY);sl_rx=0;
    lab_job_done=1;lab_done_ms=clock_ms-3499;
    ASK(7,10,rs_seq,0,SL_BUSY);lab_job_done=0;
    int *deny[]={&display,&menu_shown,&gui_state,&CURRENT_GUI_MODE,&lab_error,&job_user_pause,&stopping,
        &mlu,&bulb,&studio_preview,&studio_menu_opening,&popup,&PLAY_OR_QR_MODE};
    for(unsigned i=0;i<sizeof(deny)/sizeof(*deny);++i){
        queue(10);*deny[i]=1;execute(3);*deny[i]=0;
    }
    int *clear[]={&drive_mode,&battery_level_bars,&shooting_mode,&card_ok,&icu_uilock};
    for(unsigned i=0;i<sizeof(clear)/sizeof(*clear);++i){
        int was=*clear[i];queue(10);*clear[i]=0;execute(3);*clear[i]=was;
    }
    avail_shot=1;repeated(3);avail_shot=2;
    battery_level_bars=1;repeated(3);battery_level_bars=2;
    icu_uilock=94;repeated(3);icu_uilock=95;
    queue(10);clock_ms+=2001;execute(3);
    for(int m=SHOOTMODE_M;m<=SHOOTMODE_P;++m){
        shooting_mode=m;clock_ms+=12000;repeated(2);
    }
    clock_ms=UINT_MAX-1000;repeated(2);
    clock_ms+=11999;repeated(3);clock_ms++;repeated(2);
    clock_ms=0;repeated(2);repeated(3);
    clock_ms=12000;repeated(3);
    clock_ms=12001;repeated(2);
    assert(!shots && !plays && !menu_shown && icu_uilock==95 && !display);
    puts("PASS busy paths, card, menu, LCD, drive, AE, battery, one shot remaining, shutdown, timeout, rollover including tick 0, zero shutter calls");
}
static void revocation(void){
    clock_ms+=12000;
    queue(10);config_dirty=0;capture_key();assert(!rs_keep && !rs_lab && config_dirty);
    execute(3);assert(!shots && sl_keep==2 && sl_access==2);
    ASK(7,10,rs_seq,0,SL_DENIED);
    capture_key();assert(rs_lab==3);toggle();assert(!rs_lab && !rs_keep);
    capture_key();queue(10);menu_shown=1;sl_toggle(0,1);menu_shown=0;
    assert(!rs_lab && !rs_keep && !sl_keep && !sl_access);
    execute(3);studio_link_boot();assert(!rs_lab && !sl_access);
    sl_keep=2;rs_keep=1;studio_link_boot();
    unsigned seq=rs_seq;
    revoke_at=3;
    ASK(7,10,seq,0,SL_DENIED);
    assert(!revoke_at && rs_seq==seq && !rs_lab && !shots);
    sl_forget();
    status();
    puts("PASS pending revocation from USB capture, USB Lab or USB transfer, cancellation before commit and cold boot");
}
static void test_digic(void) {
    assert(sizeof(d5)==3200);
    assert(h33_armed && !(h34.mask&1));
    h34_poll();assert(!(h34.mask&1));
    h33_armed=0;memset(&h34,0,sizeof(h34)); /* simulate a fresh boot */
    memset(&h33,0,sizeof(h33));
    h34_poll();
    assert(h34.mask&1);
    ASK(6,H34_ITEM,0,sizeof(h34)-1,SL_BUSY);
    ASK(6,H34_ITEM,0,sizeof(h34),PTP_RC_OK);
    assert(h34.p[6].valid && h34.p[6].counters[1]==112);
    lab_job_serial=lab_job_done=1;h34_poll();
    assert(h34.p[1].serial==1);
    lab_job_serial=lab_job_done=0;
    unsigned char report[3200];
    assert(!d5_active && !d5.reason && !d5_calls);
    assert(!d5_read(report,0,sizeof(report),sl_epoch));
    clock_ms+=12000;
    queue(11);execute(2);
    unsigned seq=rs_seq;
    assert(seq && d5_active==seq && d5.seq==seq && d5_calls==1);
    assert(!d5_read(report,0,sizeof(report),sl_epoch));
    trigger[13]=trigger[20]=trigger[21]=trigger[22]=trigger[28]=1;
    d5_irq(0,(void *)(uintptr_t)(seq-1));assert(!d5.ticks);
    start_flag=0;d5_irq(0,(void *)(uintptr_t)seq);start_flag=2;
    assert(!d5.rows && !d5.clock);
    for (unsigned i=1;i<D5_TICKS;i++) d5_irq(0,(void *)(uintptr_t)seq);
    assert(!d5_active && d5.ticks==5000 && d5.rows==3 && d5.triple==4999 && d5.rd13==4999 && d5.wr20==4999);
    assert(d5.reason==1 && d5.row[0].count==4999 && d5.row[0].state==0x161c03);
    assert(!d5_read(report,1,sizeof(report),sl_epoch));
    assert(!d5_read(report,0,sizeof(report)-1,sl_epoch));
    assert(!d5_read(report,0,sizeof(report),sl_epoch+1));
    assert(d5_read(report,0,sizeof(report),sl_epoch));
    assert(!memcmp(report,&d5,sizeof(report)));
    ASK(6,D5_ITEM,0,3200,PTP_RC_OK);
    assert(h33.mask==1 && h33.seq==rs_seq && h33.p[0].data[0]==42);
    ASK(6,H33_ITEM,0,sizeof(h33),SL_BUSY);
    lab_job_done=h33.serial;card.file_number=77;h33.file=77;
    clock_ms+=4000;lab_done_ms=clock_ms-4000;
    h33_mark(7);
    ASK(6,H33_ITEM,0,sizeof(h33)-1,SL_BUSY);
    ASK(6,H33_ITEM,0,sizeof(h33),PTP_RC_OK);
    assert(h33.mask==385 && h33.p[8].data[3]==42);
    ASK(6,H34_ITEM,0,592,PTP_RC_OK);
    ASK(6,P35_ITEM,0,1920,PTP_RC_OK);
    ASK(6,P35_ITEM,0,1921,SL_BUSY);
    ASK(6,P35_ITEM,1,1920,SL_BUSY);
    assert(!s35_ram(0x00fffffcu,64) && !s35_ram(0x4ffffffc,64));
    assert(!s35_ram(0x01000001u,64) && !s35_ram(0x80000000u,64));
    assert(s35_ram(0x4fffffc0,64)==0x4fffffc0 && s35_ram(0x01000000,64)==0x41000000);
    assert(!mock_reads);
    lab_job_serial=h33.serial;
    trigger[25]=trigger[18]=1;
    unsigned char ref[5184*3];
    for(unsigned i=0;i<sizeof(ref);i++) ref[i]=i;
    for(unsigned y=0;y<=3456;y++) s35_ref(y,ref);
    assert(p35.refmask[0]==65535 && p35.refmask[1]==65535);
    assert(p35.ref[0][127][0]==(unsigned char)(3*(320+640*7)));
    assert(p35.ref[1][0][0]==(unsigned char)(321*3));
    struct d5_row r={.state=0x161c03,.route=0x0507070a,.rn=0xd70008,.rb=0x70480,.ra=0x70480,.rflags=0x20040000,.wflags=0x20000001};
    mock_addr=0xff020000;s35_tap(&r,0xc0f26c00);
    assert(!mock_reads && !p35.mask[0]);
    mock_addr=0x03000000;mock_mutate=1;s35_tap(&r,0xc0f26c00);mock_mutate=0;
    assert(!p35.mask[0] && !p35.yuv[0]);
    for(unsigned k=0;k<8;k++)s35_tap(&r,0xc0f26c00);
    assert(p35.mask[0]==255 && p35.yuv[0]==0x43000000+104*10368+640);
    st35.active_tick-=32;
    mock_addr=0x06000000;
    for(unsigned k=0;k<8;k++)s35_tap(&r,0xc0f26c00);
    assert(p35.mask[1]==255 && p35.yuv[127]==0x46000000+(104+7*216)*10368+640+7*1280);
    mock_dec=1;
    struct d5_row a={.state=0x121903,.route=0x0307070a,.rflags=0x50000,.wn=0x1af0020,.wb=0x20030,.wa=0x20078};
    struct d5_row b={.state=0x121903,.route=0x03070707,.rflags=0x50000,.rb=0x50f0f30,.wb=0x1df05a0};
    unsigned reads=mock_reads;
    s35_tap(&b,0xc0f26900);assert(mock_reads==reads);
    s35_tap(&a,0xc0f26900);mock_addr+=4096;
    s35_tap(&b,0xc0f26900);assert(mock_reads==reads);
    mock_addr-=4096;
    for(unsigned k=0;k<8;k++)s35_tap(&b,0xc0f26900);
    assert(p35.mask[2]==255 && p35.yuv[255]==0x46000000+(39+15*81)*3888+240+7*480);
    struct s35_pixels packet;
    assert(s35_read(&packet,0,sizeof(packet),rs_seq));
    assert(packet.yuv[255]==p35.yuv[255] && packet.cache[6]==0x10007);
    assert(!s35_read(&packet,0,1920,rs_seq+1));
    d5.reason=3;
    assert(s35_read(&packet,0,1920,rs_seq) && !packet.yuv[255] && !packet.flags);
    mock_addr=mock_dec=lab_job_serial=0;
    puts("PASS fixed 128-point grids, both halves, W18 to R25, RGB reference, rejected stale, torn and outside RAM");
    lab_job_done=0;
    puts("PASS heap report requires matching job, number, phase and exact length");
    clock_ms+=12000;queue(11);execute(2);
    mock_d5_mode=1;
    trigger[25]=trigger[18]=1;
    d5_irq(0,(void *)(uintptr_t)rs_seq);
    assert(d5.details==7);
    mock_d5_mode=2;
    d5_irq(0,(void *)(uintptr_t)rs_seq);
    assert(d5.details==31 && d5.changes7[1]==1 && d5.last7[1]==2);
    assert(d5.row[35].last7==0x20002);
    for(unsigned i=1;i<=50;i++) {
        mock_d5_spam=i;
        d5_irq(0,(void *)(uintptr_t)rs_seq);
    }
    assert(d5.drops && d5.drops==d5.group_loss[0] && d5.row[35].count==51);
    assert(d5.detail[0].channel==28 && d5.detail[3].channel==25 && d5.detail[4].channel==18);
    puts("PASS bounded per-channel pools, edge chronology, fixed-address details, local/SDK ownership");
    d5_over(0,(void *)(uintptr_t)seq);assert(d5_active==rs_seq);
    d5_over(0,(void *)(uintptr_t)rs_seq);assert(!d5_active && d5.reason==4);
    clock_ms+=12000;timer_rc=1;queue(11);execute(3);timer_rc=0;
    assert(!d5_active && d5.reason==4 && !d5.rows);
    clock_ms+=12000;queue(11);execute(2);lv=1;
    d5_irq(0,(void *)(uintptr_t)rs_seq);lv=0;
    assert(!d5_active && d5.reason==2 && !shots);
    puts("PASS ID 11 inactive by default, clock gate, old callbacks, timeout, overrun, cancellation, bounded trace, zero shutter calls");
}
int main(void) {
    permissions();busy_checks();test_digic();revocation();
    assert(!critical && !opened && !allocs && !sl_held && !pinned && !shots && !plays);
    printf("PASS ID 10 %u requests, 0 release calls, 0 key events, no handles\n",replies);
}
