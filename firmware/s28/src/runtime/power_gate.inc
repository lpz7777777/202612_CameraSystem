/* SPDX-License-Identifier: GPL-2.0-or-later
 * EOS 700D.115. Included by menu.c inside lab.inc after events.inc.
 * 1 = GUI hint (transient pre_shutdown_requested controls its lifetime)
 * 2 = Canon terminate request or execute, 3 = emergency abort.
 * Never wait for a worker in GuiMain or PropMgr. Existing FIO users close
 * their own handles. No forced resource release from the wrong task. */
volatile unsigned studio_lab_shutdown_kind,studio_lab_shutdown_hits;

void studio_lab_quiesce(unsigned kind)
{
    unsigned flags=cli();
    if (kind>studio_lab_shutdown_kind) studio_lab_shutdown_kind=kind;
    ++studio_lab_shutdown_hits;
    sei(flags);
    lab_signal(LAB_WORK);
    lab_signal(LAB_WATCH);
    studio_event_signal(ST_CH_FILM_APPLY);
    studio_rt_trace(ST_EV_STOP,kind,studio_lab_shutdown_hits);
}

/* Use Canon's ordinary idle timer extension only during actual work.
 * An idle queue or a user who stays in review never holds a power lock.
 * studio_pop_scalar reads ML's existing property-length registry. */
extern int studio_pop_scalar(unsigned property);
static void lab_power_tick(unsigned now)
{
    static unsigned last,armed;
    if (armed && now-last<4000u) return;
    if (lab_stopping() || !studio_pop_scalar(PROP_ICU_AUTO_POWEROFF)) return;
    last=now;
    armed=1;
    if (!lab_stopping()) powersave_prolong();
}
