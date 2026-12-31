/* SPDX-License-Identifier: GPL-2.0-or-later
 * Keep the worker preemptible on every scanline. In stills standby one
 * long, successful synchronous transfer may replace *one* voluntary
 * sleep. It is not proof that a lower-priority task has run. Never grant
 * two credits in sequence, and explicitly yield after 960 ms regardless.
 * All clocks are unsigned, including across wrap. No catch-up debt. */
#ifndef STUDIO_PACE_H
#define STUDIO_PACE_H
struct lab_pacer { unsigned since,forced,credit; };
enum { LAB_KEEP, LAB_CREDIT, LAB_SLEEP };
static inline void lab_pace_reset(struct lab_pacer *p,unsigned now)
{
    p->since=p->forced=now;
    p->credit=0;
}
static inline int lab_pace(struct lab_pacer *p,unsigned now,unsigned longest,int standby)
{
    if (longest>=10000u) p->credit=1;
    if (now-p->since<480u) return LAB_KEEP;
    unsigned skip=standby && p->credit && now-p->forced<960u;
    p->since=now;
    p->credit=0;
    if (skip) return LAB_CREDIT;
    p->forced=now;
    return LAB_SLEEP;
}
/* The watcher had to read the photo size and sample the original before
 * sealing a V2 ticket. A mature, queued ticket is the first observation.
 * A second observation (and the usual identity check) is always mandatory. */
static inline unsigned lab_settled_size(unsigned slot,unsigned version,unsigned bytes,
                                        unsigned age,int manual)
{
    return slot && version==2 && !manual && bytes>=128 && age>=160u ? bytes : 0;
}
#endif
