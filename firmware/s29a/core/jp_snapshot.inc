/* SPDX-License-Identifier: GPL-2.0-or-later
 * ABI for the optional JP29 v3 recorder. No blocking calls from GUI, IRQ or assert. */
extern int studio_jp_memory(unsigned *out,unsigned words);
int studio_jp_snapshot(unsigned *out, unsigned words)
{
    if (!out || words<12 || !studio_jp_memory(out,words)) return 0;
    out[10]=lens_info.job_state;
    unsigned flags=((!!lab_busy())<<1) | ((!!lab_running)<<2) |
                   ((!!lab_paused)<<3) | ((!!lab_shooting)<<4) |
                   ((!!get_halfshutter_pressed())<<5) | ((!!lab_stopping())<<6) |
                   ((!!studio_film_busy)<<7);
    if (!flags && !out[10] && gui_menu_shown() &&
        (CURRENT_GUI_MODE==GUIMODE_ML_MENU || (studio_direct_quick && studio_shoot_dialog())) &&
        !PLAY_OR_QR_MODE && !RECORDING && !lv && !sensor_cleaning && !ml_shutdown_requested &&
        !is_movie_mode() && DISPLAY_IS_ON && !get_halfshutter_pressed()) flags|=1;
    out[11]=flags;
    return 1;
}
