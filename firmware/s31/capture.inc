/* Repeated tethered tests are separate from a remembered file grant. */
static MENU_SELECT_FUNC(rs_capture)
{
    if (!sl_set_key || sl_set_key!=get_current_task_id() || !gui_menu_shown()) return;
    if (rs_keep || rs_lab==3) {rs_revoke(); return;}
    if (!sl_claim()) return;
    if (sl_keep==2 && sl_mode(get_ms_clock())==2 && rs_result!=1 &&
        !lab_stopping() && !is_movie_mode() && !lv && !RECORDING && !PLAY_OR_QR_MODE)
    {
        rs_keep=1;
        rs_lab=3;
        config_dirty=1;
    }
    sl_release();
}
static MENU_UPDATE_FUNC(rs_capture_show)
{
    MENU_SET_VALUE("%s",rs_keep==1 && rs_lab==3?"Test+":sl_keep==2?"OFF":"Need Upload+");
    MENU_SET_ICON(rs_lab==3?MNI_ON:MNI_OFF,0);
}
