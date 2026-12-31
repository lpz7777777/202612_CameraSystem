/* SPDX-License-Identifier: GPL-2.0-or-later
 * ML stores only the user's choice. Neither the previous grant token nor
 * the inbox counters survive a restart. Do not restore during registration:
 * ML loads the active configuration after the INIT_FUNC callbacks. */
static CONFIG_INT("studio.usb.remember",sl_keep,0);

static void sl_set_mode(unsigned mode,unsigned now)
{
    unsigned key=cli();
    sl_since=now;
    sl_epoch=(sl_epoch+now+1u)&0x7fffffffu;
    if (!sl_epoch) sl_epoch=1;
    sl_access=mode;
    sei(key);
}
void studio_link_boot(void)
{
    if (sl_keep!=1 && sl_keep!=2) {sl_keep=0;return;}
    sl_set_mode(sl_keep,get_ms_clock());
}
static void sl_forget(void)
{
    sl_disable();
    if (sl_keep) {sl_keep=0;config_dirty=1;}
}
static MENU_SELECT_FUNC(sl_remember)
{
    if (!sl_set_key || sl_set_key!=get_current_task_id() || !gui_menu_shown()) return;
    if (!sl_claim()) {sl_forget();return;}
    if (sl_keep==2 || lab_stopping()) sl_forget();
    else if (!is_movie_mode() && !lv && !RECORDING && !PLAY_OR_QR_MODE)
    {
        sl_keep=sl_keep==1?2:1;
        config_dirty=1;
        sl_set_mode(sl_keep,get_ms_clock());
    }
    sl_release();
}
static MENU_UPDATE_FUNC(sl_remember_show)
{
    MENU_SET_VALUE("%s",sl_keep==2?"Upload":sl_keep==1?"Read":"OFF");
    MENU_SET_ICON(sl_keep?MNI_ON:MNI_OFF,0);
}
static struct menu_entry sl_persistent_menu[]={
    {.name="USB remember",.select=sl_remember,.update=sl_remember_show,.icon_type=IT_ACTION,
     .help="SET: OFF / Read / Upload. All USB hosts. Saved on exit."}
};
