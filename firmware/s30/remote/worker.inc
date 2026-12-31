/* Included in menu.c. Execute only on the existing ML redraw task.
 * The USB transaction never waits for menu or shutter completion. */
extern int studio_lab_draw(unsigned id,int (*render)(void));
extern void studio_lab_expire(int force);
static int rs_paint(void)
{
    int ok=0;
    if (!take_semaphore(menu_sem,40))
    {
        int cancelled=menu_redraw_cancel;
        menu_redraw_cancel=0;
        ok=studio_draw_menus(NULL) && !menu_redraw_cancel;
        menu_redraw_cancel=cancelled;
        give_semaphore(menu_sem);
    }
    return ok;
}
static int rs_execute(unsigned op)
{
    if (!sl_grant(rs_epoch,2) || !rs_available() || (unsigned)(get_ms_clock()-rs_when)>2000u ||
        studio_popup_active() || studio_preview || menu_redraw_blocked || studio_menu_opening ||
        SUBMENU_OR_EDIT || menu_lv_transparent_mode || menu_help_active || customize_mode ||
        junkie_mode || !menu_sem || !gui_sem) return 3;
    if (op<=6)
    {
        if (PLAY_OR_QR_MODE || (!studio_style && op!=1)) return 3;
        if (menu_shown && (op<=2 || !sl_panel_on() || (icu_uilock&0xfffe))) return 3;
        if (op==2)
        {
            reorder_quick();
            menu_first_by_icon=ST_QUICK;
            select_menu_by_icon(ST_QUICK);
        }
        if (op>=3)
        {
            struct menu *m=get_selected_toplevel_menu();
            if (!m) return 3;
            if (op<5) menu_move(m,op==3?-1:1);
            else menu_entry_move(m,op==5?-1:1);
            if (menu_shown)
            {
                menu_damage=1;
                menu_redraw();
                return 2;
            }
        }
        if (op!=1) menu_make_sure_selection_is_valid();
        if (!rs_available() || menu_shown) return 3;
        if (!studio_lab_draw(rs_seq+1,op==1?NULL:rs_paint)) return 4;
        if (!rs_lab || !sl_grant(rs_epoch,2)) {studio_lab_expire(1);return 3;}
        return 2;
    }
    /* No operation to change a Canon lock, send SET, confirm a dialog or
     * invoke a menu item. Normal camera restrictions remain in effect. */
    studio_lab_expire(1);
    if (!sl_panel_on() || icu_uilock || !q_allowed()) return 3;
    if (op==7 && menu_shown) {gui_stop_menu();return 2;}
    if (menu_shown || !studio_shoot_dialog() || sl_busy()) return 3;
    if (op==7) {gui_open_menu();return 2;}
    if (op==8) {fake_simple_button(BGMT_PLAY);return 2;}
    if (op==9 && drive_mode==DRIVE_SINGLE && avail_shot>1 && burst_count>0 &&
        job_state_ready_to_take_pic() && !is_bulb_mode() && lens_info.raw_shutter &&
        battery_level_bars>=2 && !get_mlu() && !ml_shutdown_requested &&
        (shooting_mode==SHOOTMODE_M || shooting_mode==SHOOTMODE_AV ||
         shooting_mode==SHOOTMODE_TV || shooting_mode==SHOOTMODE_P) &&
        sl_grant(rs_epoch,2) && rs_available())
    {
        /* Same single non-MLU release as lens.c on this model. No wait
         * loop, AF override, delayed retries or synthetic press and hold. */
        call("Release");
        return 2;
    }
    return 3;
}
