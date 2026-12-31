/* SPDX-License-Identifier: GPL-2.0-or-later
 * One DryOS signal per single consumer. Signals are hints, never the
 * state or the work list. A wake arriving just before take is retained.
 * Every producer writes the state first. No I/O from property callbacks. */
enum lab_channel {LAB_WATCH, LAB_WORK, LAB_VIEW, LAB_SIGNALS};
static struct semaphore *volatile lab_event[LAB_SIGNALS];
static volatile unsigned lab_wakes[LAB_SIGNALS];
static void lab_signal(enum lab_channel which)
{
    struct semaphore *event=lab_event[which];
    if (event) give_semaphore(event);
}
static void lab_listen(enum lab_channel which,const char *name)
{
    lab_event[which]=create_named_semaphore(name,SEM_CREATE_LOCKED);
}
static void lab_wait_event(enum lab_channel which,unsigned ms)
{
    if (lab_event[which]) take_semaphore(lab_event[which],ms);
    else msleep(MIN(ms,which==LAB_VIEW?40u:60u));
    ++lab_wakes[which];
}
void studio_capture_wake(void)
{
    lab_signal(LAB_WATCH);
}
extern void studio_trim_graphics(void);
