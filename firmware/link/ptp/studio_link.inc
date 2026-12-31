/* SPDX-License-Identifier: GPL-2.0-or-later
 * EOS 700D.115 Studio Link v1. Built into menu.c; no module lifetime.
 * No sessions, buffers or transfer handles survive a reboot.
 */
#ifndef SL_HOST_TEST
#include "ptp.h"
#endif
#define SL_PTP_OP     0x9997u
#define SL_LEASE_MS   600000u
#define SL_PACKET     16384u
#define SL_JSON       640u
#define SL_FILE_MAX   4194304u

/* Never take a blocking mutex on either GUI or PTP. Only these four
 * words need serialization. DryOS on this model has one core. */
static volatile unsigned sl_held,sl_access,sl_epoch,sl_since;
static int sl_claim(void)
{
    unsigned key=cli();
    int ok=!sl_held;
    if (ok) sl_held=1;
    sei(key);
    return ok;
}
static void sl_release(void)
{
    unsigned key=cli();
    sl_held=0;
    sei(key);
}
static void sl_disable(void)
{
    unsigned key=cli();
    sl_access=0;
    sei(key);
}
static unsigned sl_mode(unsigned now)
{
    unsigned key=cli(),mode=sl_access;
    if (mode && now-sl_since>=SL_LEASE_MS) mode=sl_access=0;
    sei(key);
    return mode;
}

/* A fresh token scopes each grant. It is not a secret. Access requires
 * explicit SET on the camera and expires even if the host keeps polling. */
static MENU_SELECT_FUNC(sl_toggle)
{
    if (!sl_set_key || sl_set_key!=get_current_task_id() || !gui_menu_shown()) return;
    /* Never make revocation wait for a blocked receive. The handoff to
     * staging checks this flag again once all bytes have arrived. */
    if (!sl_claim()) { sl_disable();return; }
    unsigned now=get_ms_clock(),mode=sl_mode(now);
    if (mode==2 || lab_stopping()) sl_disable();
    else if (!is_movie_mode() && !lv && !RECORDING && !PLAY_OR_QR_MODE)
    {
        unsigned key=cli();
        sl_since=now;
        sl_epoch=(sl_epoch+now+1u)&0x7fffffffu;
        if (!sl_epoch) sl_epoch=1;
        sl_access=mode+1;
        sei(key);
    }
    sl_release();
}
static MENU_UPDATE_FUNC(sl_show)
{
    unsigned mode=sl_mode(get_ms_clock());
    MENU_SET_VALUE("%s",mode==2?"Upload":mode?"Read":"OFF");
    MENU_SET_ICON(mode?MNI_ON:MNI_OFF,0);
}
static struct menu_entry studio_link_menu[]={
    {.name="Studio USB",.select=sl_toggle,.update=sl_show,.icon_type=IT_ACTION,
     .help="SET: off / read / upload. Connect USB after enabling."}
};

static int sl_busy(void)
{
    return !q_allowed() || lab_busy() || lab_running || lab_head!=lab_tail ||
           lab_shooting || lens_info.job_state || studio_film_busy || lab_publishing ||
           get_halfshutter_pressed() || is_intervalometer_running() || sensor_cleaning ||
           RECORDING || is_movie_mode() || lv || LV_PAUSED || PLAY_OR_QR_MODE ||
           CURRENT_GUI_MODE==GUIMODE_PLAY ||
           (lab_job_done && (unsigned)(get_ms_clock()-lab_done_ms)<3500u);
}

/* Status is the only request allowed while a job is running. All numeric
 * fields come from counters already maintained for the Studio menus. */
static int sl_json(char *buf)
{
    unsigned now=get_ms_clock(),mode=sl_mode(now);
    if (!mode) return snprintf(buf,SL_JSON,
        "{\"magic\":\"SLK1\",\"build\":\"S29.2\",\"token\":0,\"write\":0}");
    unsigned key=cli(),queued=lab_tail-lab_head,dec=lab_diag.dec,
             grade=lab_diag.grade,enc=lab_diag.enc;
    sei(key);
    return snprintf(buf,SL_JSON,
        "{\"magic\":\"SLK1\",\"build\":\"S29.2\",\"token\":%d,\"write\":%d,"
        "\"battery\":%d,\"state\":%d,\"progress\":%d,\"cr2\":%d,"
        "\"queued\":%d,\"paused\":%d,\"error\":%d,\"film\":%d,"
        "\"dec_ms\":%d,\"lut_ms\":%d,\"enc_ms\":%d,\"uptime_ms\":%d,"
        "\"ttl\":%d,\"busy\":%d,\"received\":%d,"
        "\"play\":%d,\"resumes\":%d,\"refused\":%d}",
        sl_epoch,mode==2,battery_level_bars,studio_lab_state,studio_lab_progress,
        cr_progress,queued,!!(lab_paused || job_user_pause),lab_error,studio_film_current_id(),
        dec/1000,grade/1000,enc/1000,now&0x7fffffffu,(SL_LEASE_MS-(now-sl_since)+999)/1000,
        sl_busy(),sl_received(),studio_lab_play_drops,studio_lab_play_resumes,studio_lab_play_refused);
}

#include "studio_link_io.inc"
