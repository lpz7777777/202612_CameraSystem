    Sha256_Init(&t_hash);
    Sha256_Final(&t_hash,t_sha);
    TC(t_call(1,0,0,0,PTP_RC_OK));
    t_step=1;
    while (sl_access!=2) msleep(100);
    TC(t_call(7,10,0,0,SL_DENIED));
    t_step=2;
    while (rs_lab!=1) msleep(100);
    TC(t_call(7,10,0,0,SL_DENIED));
    TC(t_call(1,0,0,0,PTP_RC_OK));
    t_step=3;
    while (rs_lab!=2) msleep(100);
    /* In ordinary QEMU the body has no Canon USB session. A successful
     * transport acknowledgement cannot stand in for the worker's decision. */
    for (unsigned i=0;i<3;i++)
    {
        if (i==1) while (rs_lab!=3) msleep(100);
        if (i==2)
        {
            while (gui_menu_shown()) msleep(100);
            msleep(1600);
            TC(sl_panel_on() && !(icu_uilock & 0xffff));
        }
        else TC(gui_menu_shown());
        if (i) TC(t_call(7,9,i,0,SL_DENIED));
        TC(t_call(7,10,i+1,0,SL_INVALID));
        TC(t_call(7,i==2?11:10,i,0,PTP_RC_OK));
        unsigned start=get_ms_clock();
        while (rs_result==1 && (unsigned)(get_ms_clock()-start)<6000) msleep(25);
        TC(rs_result==3 && rs_seq==i+1 && rs_lab==(i?3:1));
        TC(!d5_active && !rs_last_grant && !studio_lab_frame && !lab_shooting && lab_head==lab_tail);
        TC(t_call(7,10,i,0,SL_INVALID));
        if (!i) TC(t_call(7,10,1,0,SL_DENIED));
        TC(t_call(1,0,0,0,PTP_RC_OK));
        t_step=4+i;
    }
out:
    return;
}
TASK_CREATE("USB_fixture",test_bridge,0,0x1d,0x3000);
#undef TC
