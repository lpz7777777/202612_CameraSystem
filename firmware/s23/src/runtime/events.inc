/* SPDX-License-Identifier: GPL-2.0-or-later
 * In-memory trace and signal channels. No formatting or I/O in callbacks.
 * Each consumer creates its own semaphore once, never in a producer. */
#define LAB_WATCH ST_CH_WATCH
#define LAB_WORK ST_CH_WORK
#define lab_signal studio_event_signal
#define lab_wait_event studio_event_wait
static struct semaphore *volatile lab_event[ST_CH_COUNT];
static volatile unsigned lab_wakes[ST_CH_COUNT];
static const char *const rt_names[ST_CH_COUNT]={"film.shot","film.work","film.apply"};
#define ST_TRACE_COUNT 64u
struct rt_sample { unsigned stamp,kind,a,b; };
static volatile struct rt_sample rt_samples[ST_TRACE_COUNT];
static volatile unsigned rt_next,rt_lost;
static volatile unsigned rt_saved,rt_unsaved;

void studio_rt_trace(unsigned kind,unsigned a,unsigned b)
{
    /* No DryOS calls while IRQs are masked. A timestamp is indicative;
     * the sequence inside the critical section defines record order. */
    unsigned now=get_ms_clock();
    unsigned flags=cli();
    unsigned seq=rt_next;
    if (seq-rt_saved>=ST_TRACE_COUNT) {++rt_lost; ++rt_saved;}
    rt_samples[seq%ST_TRACE_COUNT]=(struct rt_sample){now,kind,a,b};
    rt_next=seq+1;
    sei(flags);
}
void studio_event_listen(unsigned ch)
{
    if (ch>=ST_CH_COUNT || lab_event[ch]) return;
    /* Each channel has a single task (or mutually exclusive film tasks). */
    lab_event[ch]=create_named_semaphore(rt_names[ch],SEM_CREATE_LOCKED);
}
void studio_event_signal(unsigned ch)
{
    if (ch>=ST_CH_COUNT) return;
    struct semaphore *sem=lab_event[ch];
    if (sem) give_semaphore(sem);
}
void studio_event_wait(unsigned ch,unsigned ms)
{
    if (!ms || ch>=ST_CH_COUNT) return;  /* zero means infinite in DryOS */
    struct semaphore *sem=lab_event[ch];
    if (sem) take_semaphore(sem,ms);
    else msleep(MIN(ms,60u));
    ++lab_wakes[ch];
}
void studio_capture_wake(void)
{
    studio_event_signal(ST_CH_WATCH);
}
extern void studio_trim_graphics(void);
