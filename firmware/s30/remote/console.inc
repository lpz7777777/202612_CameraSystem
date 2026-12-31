/* SPDX-License-Identifier: GPL-2.0-or-later
 * Remote lab is a physical, single-boot choice, independent of the saved
 * transfer grant. No SET, erase, generic key code, menu write or path. */
extern int studio_lab_pixels(unsigned id,unsigned char *dst,unsigned off,unsigned n);
static MENU_SELECT_FUNC(rs_toggle)
{
    if (!sl_set_key || sl_set_key!=get_current_task_id() || !gui_menu_shown()) return;
    unsigned mode=0;
    if (rs_lab<2 && sl_mode(get_ms_clock())==2 && !lab_stopping() && rs_result!=1)
        mode=rs_lab+1;
    rs_lab=mode;
    if (!mode) studio_lab_frame=0;
}
static MENU_UPDATE_FUNC(rs_show)
{
    MENU_SET_VALUE("%s",rs_lab==2?"Shot x1":rs_lab?"Panel":"OFF");
    MENU_SET_ICON(rs_lab?MNI_ON:MNI_OFF,0);
}
static struct menu_entry rs_menu[]={
    {.name="USB Lab",.select=rs_toggle,.update=rs_show,.icon_type=IT_ACTION,
     .help="Upload + SET: screen and navigation / one photo / off. Until restart."}
};
static int rs_available(void)
{
    return rs_lab && !lab_stopping() && !lv && !LV_PAUSED && !RECORDING &&
        !is_movie_mode() && !sensor_cleaning && !get_halfshutter_pressed() &&
        !lens_info.job_state && !lab_busy() && !lab_running && lab_head==lab_tail &&
        !lab_shooting && !studio_film_busy && !lab_publishing && !is_intervalometer_running() &&
        !EXT_MONITOR_CONNECTED && !sl_rx && !q_review &&
        (!lab_job_done || (unsigned)(get_ms_clock()-lab_done_ms)>=3500u);
}
static unsigned rs_request(struct ptp_context *ctx,unsigned cmd,unsigned id,
                          unsigned off,unsigned n,unsigned token)
{
    if (!sl_grant(token,2) || !rs_lab) return SL_DENIED;
    if (!rs_available() || rs_result==1) return SL_BUSY;
    if (cmd==7)
    {
        if (id<1 || id>9 || n || off!=rs_seq || rs_seq>=0x7ffffffeu) return SL_INVALID;
        unsigned now=get_ms_clock();
        unsigned key=cli();
        if (!rs_lab || sl_access!=2 || sl_epoch!=token || (id==9 && rs_lab!=2))
        {sei(key);return SL_DENIED;}
        if (id==9) rs_lab=1; /* one attempt, never retry a shutter request */
        rs_epoch=token;
        rs_when=now;
        rs_cmd=id;
        studio_lab_frame=0;
        rs_seq++;
        rs_result=1;
        sei(key);
        return PTP_RC_OK;
    }
    if (!n || n>SL_PACKET || off>=345600 || n>345600-off ||
        (id==1 && (off || n!=1024))) return SL_INVALID;
    unsigned char *buf=__mem_malloc(n,MEM_LAB_PIN|MEM_DMA,__FILE__,__LINE__);
    if (!buf) return SL_BUSY;
    int ok=id==0 ? sl_panel(buf,off,n) :
           id==1 ? sl_panel_palette(buf,off,n) : studio_lab_pixels(id,buf,off,n);
    unsigned rc=ok && sl_grant(token,2) && rs_available() ?
        (unsigned)sl_send(ctx,buf,n):SL_BUSY;
    __mem_free(buf);
    return rc;
}
