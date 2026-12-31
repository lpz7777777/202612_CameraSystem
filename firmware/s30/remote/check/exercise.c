/* SPDX-License-Identifier: GPL-2.0-or-later */
static void toggle(void) {
    int was=menu_shown;menu_shown=1;rs_menu[0].select(NULL,1);menu_shown=was;
}
static void status(void) {
    request(1,0,0,0,0,PTP_RC_OK);
    assert(sent>0 && (unsigned)sent<SL_JSON && data[sent-1]=='}');puts(data);
}
static void queue(unsigned op) {
    unsigned seq=rs_seq;
    ASK(7,op,seq,0,PTP_RC_OK);
    assert(rs_seq==seq+1 && rs_result==1 && rs_cmd==op && !studio_lab_frame);
    ASK(7,op,rs_seq,0,SL_BUSY);
    ASK(6,1,0,1024,SL_BUSY);
    ASK(2,1,0,0,SL_BUSY);
}
static void execute(unsigned outcome) {
    assert(rs_result==1);
    rs_result=rs_execute(rs_cmd);
    assert(rs_result==outcome && !bmp_lock && !menu_lock && !target);
}
static void controls(void) {
    menu_shown=0;clock_ms=500;sl_set_key=41;
    status();toggle();assert(!rs_lab);
    menu_shown=1;sl_toggle(0,1);toggle();assert(!rs_lab);
    ASK(7,2,0,0,SL_DENIED);
    sl_toggle(0,1);menu_shown=0;assert(sl_access==2);
    sl_set_key=0;toggle();sl_set_key=42;toggle();sl_set_key=41;
    rs_toggle(0,1);assert(!rs_lab);toggle();assert(rs_lab==1);
    ASK(7,0,0,0,SL_INVALID);ASK(7,10,0,0,SL_INVALID);
    ASK(7,2,1,0,SL_INVALID);ASK(7,2,0,1,SL_INVALID);ASK(7,9,0,0,SL_DENIED);
    request(6,1,0,1024,sl_epoch+1,SL_DENIED);
    ASK(6,0,UINT_MAX,1,SL_INVALID);ASK(6,0,345599,2,SL_INVALID);
    ASK(6,1,1,1024,SL_INVALID);ASK(6,1,0,1023,SL_INVALID);
    ASK(6,0,0,16385,SL_INVALID);ASK(6,2,0,1,SL_BUSY);
    ASK(6,0,0,16384,PTP_RC_OK);display=0;
    ASK(6,0,0,16384,SL_BUSY);ASK(6,1,0,1024,PTP_RC_OK);
    oom=1;ASK(6,1,0,1024,SL_BUSY);oom=0;
    for(int i=0;i<6;i++){
        fail_block=i;queue(1);execute(4);assert(!pinned && !studio_lab_frame);
    }
    fail_block=-1;
    shutdown_block=3;queue(1);execute(4);assert(!pinned && !studio_lab_frame);
    shutdown_block=-1;stopping=0;
    uint8_t *old=dash_canvas;dash_canvas=NULL;
    queue(1);execute(4);assert(!pinned && !studio_lab_frame);dash_canvas=old;
    queue(1);execute(2);
    for(int t=0;t<=2;t++){
        if(t){theme=t;queue(1);execute(2);}
        unsigned id=studio_lab_frame;assert(id==rs_seq+1 && pinned==6);
        memset(surface,0xff,sizeof(surface));
        for(unsigned i=0;i<345600;i+=SL_PACKET){
            unsigned n=MIN(345600-i,SL_PACKET);
            ASK(6,id,i,n,PTP_RC_OK);
            assert(sent==(int)n);
            for(unsigned j=0;j<n;j++)assert((unsigned char)data[j]==(uint8_t)(i+j+t));
        }
        ASK(6,id+1,0,1,SL_BUSY);
    }
    clock_ms+=8000;studio_lab_expire(0);assert(pinned==6 && studio_lab_frame);
    clock_ms++;studio_lab_expire(0);assert(!pinned && !studio_lab_frame);
    ASK(6,rs_seq+1,0,1,SL_BUSY);
    puts("PASS 6 strip allocation failures, mid-allocation shutdown, missing canvas, frozen frame, expiry");
    queue(2);execute(2);assert(m.icon==ST_QUICK);
    queue(3);execute(2);assert(tab_moves==-1);
    queue(4);execute(2);assert(!tab_moves);
    queue(5);execute(2);assert(row_moves==-1);
    queue(6);execute(2);assert(!row_moves);
    lock_busy=1;queue(2);execute(4);assert(!studio_lab_frame);lock_busy=0;
    drop_draw=1;queue(2);
    execute(4);assert(!pinned && !studio_lab_frame && !menu_redraw_cancel);
    menu_redraw_cancel=1;drop_draw=0;queue(2);execute(2);
    assert(menu_redraw_cancel && studio_lab_frame);menu_redraw_cancel=0;
    puts("PASS cancelled redraw discarded, prior cancellation state restored");
    queue(7);execute(3);queue(8);execute(3);
    display=1;queue(7);execute(2);assert(menu_shown);
    queue(3);execute(2);assert(redraws && menu_damage && tab_moves==-1);
    queue(6);execute(2);assert(row_moves==1);
    queue(7);execute(2);assert(!menu_shown);
    queue(8);execute(2);assert(plays==1);
    puts("PASS permission, packet bounds, 3 full offscreen frames, stale frame, navigation and PLAY");
}
static void one_shot(void) {
    lens_info.raw_shutter=50;
    toggle();assert(rs_lab==2);status();
    revoke_at=3;unsigned seq=rs_seq;
    ASK(7,9,seq,0,SL_DENIED);
    assert(!revoke_at && !rs_lab && rs_seq==seq && !shots);
    puts("PASS simultaneous Lab OFF and one-shot request leaves Lab disabled");
    toggle();toggle();
    queue(9);assert(rs_lab==1 && !shots);
    execute(2);assert(shots==1);ASK(7,9,rs_seq,0,SL_DENIED);
    ASK(7,9,rs_seq-1,0,SL_INVALID);
    int *bad[]={&drive_mode,&shooting_mode,&avail_shot,&burst_count,&ready,&lens_info.raw_shutter,
                &display,&dialog,&battery_level_bars,&card_ok};
    for(unsigned i=0;i<sizeof(bad)/sizeof(*bad);i++){
        int prior=*bad[i];toggle();queue(9);*bad[i]=0;
        execute(3);assert(shots==1 && rs_lab==1);*bad[i]=prior;
    }
    int *busy[]={&stopping,&shutter,&studio_preview,&studio_menu_opening,&popup,&PLAY_OR_QR_MODE,
                 &lv,&LV_PAUSED,&movie,&sensor_cleaning,&lab_running,&lab_shooting,&lab_publishing,
                 &studio_film_busy,&RECORDING,&EXT_MONITOR_CONNECTED,&interval,&icu_uilock,&bulb,&mlu};
    for(unsigned i=0;i<sizeof(busy)/sizeof(*busy);i++){
        toggle();queue(9);*busy[i]=1;
        execute(3);assert(shots==1 && rs_lab==1);*busy[i]=0;
    }
    toggle();queue(9);clock_ms+=2001;execute(3);assert(shots==1);
    toggle();queue(9);toggle();execute(3);assert(!rs_lab && shots==1);
    toggle();toggle();queue(9);sl_disable();execute(3);assert(!rs_lab && shots==1);
    sl_set_mode(2,UINT_MAX-999);clock_ms=UINT_MAX-999;toggle();toggle();queue(9);
    clock_ms+=2001;execute(3);assert(shots==1);
    toggle();queue(9);clock_ms+=SL_LEASE_MS;execute(3);assert(shots==1 && !rs_lab && !sl_access);
    puts("PASS one mocked release, failed attempts consumed, 30 invalid or busy states, cancellation, timeout, rollover, power off");
}
int main(void) {
    controls();one_shot();
    sl_set_mode(2,clock_ms);toggle();
    rs_seq=0x7ffffffeu;ASK(7,1,rs_seq,0,SL_INVALID);
    studio_lab_frame=INT_MAX;rs_result=4;
    gui_state=CURRENT_GUI_MODE=battery_level_bars=card.file_number=INT_MIN;
    cr_progress=studio_lab_play_drops=studio_lab_play_resumes=studio_lab_play_refused=0x80000000u;
    lab_diag.dec=lab_diag.grade=lab_diag.enc=UINT_MAX;
    studio_lab_progress=studio_lab_state=lab_error=INT_MIN;icu_uilock=INT_MAX;
    status();sl_disable();status();
    assert(!critical && !opened && !allocs && !sl_held && !pinned && high_water==6);
    printf("PASS %u requests, %d mocked shutter call, no retained handles\n",replies,shots);
}
