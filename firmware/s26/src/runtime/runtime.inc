/* SPDX-License-Identifier: GPL-2.0-or-later
 * 700D.115. Shared policy for Studio tasks. No new stack, task, timer or
 * mailbox. Signals may be coalesced: the owner and job queue are authoritative.
 * A role denotes permission; it never grants access to an unchecked address.
 */
extern int studio_dashboard;
volatile unsigned studio_rt_flips,studio_rt_epoch,studio_rt_drops;
static volatile unsigned rt_prev,rt_work_wait;
extern volatile unsigned studio_rt_peak,studio_rt_denied;

/* No allocation, waits or property writes. This is also used in frame
 * callbacks. Per-feature checks (active dialog, front flag, zoom etc.)
 * still apply. A transparent stock chooser is the only LV menu exception. */
int studio_rt_owner(void)
{
    if (lab_stopping() || lab_shooting || lens_info.job_state || sensor_cleaning ||
        !DISPLAY_STATEOBJ || !DISPLAY_IS_ON || EXT_MONITOR_CONNECTED ||
        RECORDING || is_movie_mode() || LV_PAUSED) return ST_RT_CANON;
    if (lv && lv_dispsize==1 && !get_halfshutter_pressed() &&
        ((!menu_shown && !studio_menu_opening && !studio_preview &&
          gui_state==GUISTATE_IDLE && CURRENT_GUI_MODE<=3) ||
         (studio_preview_ready() && studio_film_lv_active()))) return ST_RT_LIVE;
    if (menu_shown)
    {
        if (studio_preview || get_halfshutter_pressed()) return ST_RT_CANON;
        if (studio_popup_active()) return ST_RT_POP;
        return ST_RT_MENU;
    }
    if (!lv && !CURRENT_GUI_MODE && gui_state==GUISTATE_IDLE && studio_dashboard)
        return ST_RT_DASH;
    return ST_RT_CANON;
}

#include "work_policy.h"

/* Keep the hot paths short. The worker and admission checks share the
 * same reason codes, so the reported pause always has an explicit owner. */
static unsigned rt_blocked(int commit)
{
    if (lab_stopping()) return ST_HALT;
    if (lab_shooting || lens_info.job_state || get_halfshutter_pressed()) return ST_SHUTTER;
    if (sensor_cleaning || RECORDING || is_movie_mode() || is_intervalometer_running()) return ST_DEVICE;
    if (lv || LV_PAUSED) return ST_VIEWFINDER;
    if (PLAY_MODE || CURRENT_GUI_MODE==GUIMODE_PLAY) return ST_PLAYBACK;
    /* Only the visible Studio center on the ML host may finish publication.
     * A mode change, native playback or pending shutdown always takes priority. */
    if (commit && menu_shown && !studio_menu_opening && !PLAY_OR_QR_MODE &&
        CURRENT_GUI_MODE==GUIMODE_ML_MENU && gui_state!=GUISTATE_MENUDISP &&
        !studio_preview && !studio_menu_returning && job_center_active()) return ST_READY;
    if (commit && (PLAY_OR_QR_MODE || menu_shown || studio_menu_opening || CURRENT_GUI_MODE))
        return ST_DIALOG;
    if (gui_state!=GUISTATE_IDLE && (commit || !(menu_shown || QR_MODE))) return ST_DIALOG;
    return ST_READY;
}
static int rt_can_develop(int commit)
{
    return rt_blocked(commit)==ST_READY;
}

int studio_rt_can(int role)
{
    if (role==ST_RT_LAB) return rt_can_develop(0);
    return studio_rt_owner()==role;
}

/* Existing DryOS signal channels wake the paused worker on a transition,
 * including release of the shutter or return from playback. No busy polling
 * and no reliance on delivery of every GUI or delayed property event. */
static void rt_observe(void)
{
    unsigned owner=studio_rt_owner();
    unsigned state=owner | (!!lv<<4) | (!!menu_shown<<5) |
                   (!!get_halfshutter_pressed()<<6) |
                   (!!(lab_shooting || lens_info.job_state)<<8) |
                   (!!PLAY_OR_QR_MODE<<9) | (!!studio_menu_returning<<10);
    if (state==rt_prev) return;
    /* There are GUI and property producers. Never lose an increment to
     * a preemption, including a quick return to the previous owner. */
    unsigned flags=cli();
    unsigned old=rt_prev;
    if (old!=state) {rt_prev=state; ++studio_rt_epoch;}
    sei(flags);
    if (old==state) return;
    studio_rt_trace(ST_EV_STATE,old,state);
    if (rt_work_wait) lab_signal(LAB_WORK);
}

static void rt_wait_worker(int commit,unsigned token)
{
    rt_work_wait=1;
    unsigned reason=rt_blocked(commit);
    if (token==lab_cancel && reason!=ST_HALT && !rt_can_develop(commit))
    {
        if (lab_diag.pause_reason!=reason)
            studio_rt_trace(ST_EV_PAUSE,reason,commit);
        lab_diag.pause_reason=reason;
        unsigned t=get_ms_clock();
        lab_wait_event(LAB_WORK,rt_fallback_ms(reason));
        unsigned elapsed=(unsigned)get_ms_clock()-t;
        if (reason<ST_REASON_COUNT) lab_diag.stall_ms[reason]+=elapsed;
    }
    rt_work_wait=0;
}

/* The vblank path may not sleep, take a lock or access the card. Its
 * dedicated counter also invalidates partial copies onto a reused page. */
void studio_rt_before_flip(void)
{
    extern void studio_dashboard_before_flip(void);
    ++studio_rt_flips;
    if (menu_shown || studio_menu_returning) studio_film_before_flip();
    else studio_dashboard_before_flip();
}

int studio_rt_commit(int role,unsigned epoch,unsigned flips,const void *page)
{
    if (epoch==studio_rt_epoch && flips==studio_rt_flips &&
        page==bmp_vram_raw() && ((uintptr_t)page&0xfff)==0x100 &&
        studio_rt_can(role) && canon_gui_front_buffer_disabled()) return 1;
    ++studio_rt_drops;
    return 0;
}

#include "menu_commit.inc"

void *studio_rt_alloc(int role,unsigned bytes,int flags)
{
    if (!bytes || bytes>16u*1024*1024 || (flags&~(MEM_DMA|MEM_LAB_PIN|MEM_LAB)))
        return 0;
    if (role==ST_RT_LIVE)
    {
        if (!studio_rt_can(role)) return 0;
        /* Optional work must never borrow the shooting pool. */
        flags=(flags&MEM_DMA)|MEM_LAB_PIN;
        if (role==ST_RT_LIVE && bytes>512*1024)
        {
            studio_trim_graphics();
            if (!studio_rt_can(role)) return 0;
        }
    }
    else if (role==ST_RT_DASH)
    {
        /* Boot-time shared canvas. No GUI state exists yet. Keep it
         * strictly on the reserved regular heap, never a shooting pool. */
        if (flags!=(MEM_LAB_PIN|MEM_DMA) || bytes>768*1024) return 0;
    }
    else if (role!=ST_RT_LAB || lab_stopping()) return 0;
    if (!(flags&(MEM_LAB|MEM_LAB_PIN))) flags|=MEM_LAB_PIN;
    if ((flags&(MEM_LAB|MEM_LAB_PIN))==(MEM_LAB|MEM_LAB_PIN)) return 0;
    /* Admission is only a hint, allocation can block on ML's allocator.
     * A late optional allocation must not outlive its owner. */
    void *result=__mem_malloc(bytes,flags,__FILE__,__LINE__);
    if (!result) studio_rt_trace(ST_EV_ALLOC,role,bytes);
    else if ((role==ST_RT_LIVE && !studio_rt_can(role)) ||
             (role==ST_RT_LAB && lab_stopping()))
    {
        free(result);
        return 0;
    }
    return result;
}
void studio_rt_free(void *ptr) {free(ptr);}
