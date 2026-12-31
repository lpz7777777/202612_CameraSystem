    /* This only acknowledges the handoff to the normal Canon camera API.
     * It never unlocks the panel and never actuates or schedules a release. */
    if (op==10)
    {
        unsigned now=get_ms_clock();
        if (!now) now=1;
        if (!rs_lab || (rs_lab!=1 && (rs_lab!=3 || rs_keep!=1 || sl_keep!=2)) ||
            !sl_grant(rs_epoch,2) || !rs_available() || sl_busy() ||
            menu_shown || gui_state || CURRENT_GUI_MODE || lab_error || job_user_pause ||
            (icu_uilock & 0xffff)!=95 || sl_panel_on() ||
            drive_mode!=DRIVE_SINGLE || avail_shot<2 || battery_level_bars<2 ||
            get_mlu() || is_bulb_mode() || ml_shutdown_requested ||
            !(shooting_mode==SHOOTMODE_M || shooting_mode==SHOOTMODE_AV ||
              shooting_mode==SHOOTMODE_TV || shooting_mode==SHOOTMODE_P) ||
            (rs_last_grant && now-rs_last_grant<12000u))
            return 3;
        rs_last_grant=now;
        return 2;
    }
