/* SPDX-License-Identifier: GPL-2.0-or-later
 * Two-shot window only. No new disk format: each continuation has its
 * own checked JPEG and PND/JOK receipt before it can enter this queue.
 * The worker alone reads the timing snapshots. The ring is also used
 * by the watcher; do not mutate its tail or hold IRQs across an I/O. */
#define LAB_SPLIT 12
struct lab_turn {
    unsigned token,slot,sequence,seal,since;
    struct lab_metrics metrics;
};
static struct lab_turn lab_turns[2];

static int lab_same_turn(const struct lab_turn *t,const struct lab_request *j)
{
    return j->ready_bytes && t->slot && t->token==j->token && t->slot==j->slot &&
        t->sequence==j->sequence && t->seal==j->seal;
}

static int lab_split(const struct lab_request *j,unsigned bytes,unsigned sum)
{
    if (!j->slot || j->manual || j->restart || j->ready_bytes || j->ticket_version!=2 ||
        j->cr_mode!=1 || !bytes || !studio_lab_auto || !studio_lab_raw || cr_recovery ||
        lab_abort(j->token) || !rt_can_develop(1)) return 0;
    unsigned now=get_ms_clock();
    unsigned flags=cli(),h=lab_head,n=lab_tail-h;
    if (!lab_queue || !n || n>=LAB_QSIZE || lab_cancel!=j->token ||
        job_user_pause || job_request.action) { sei(flags); return 0; }
    struct lab_request *front=lab_queue+(h%LAB_QSIZE);
    /* A, B -> B, A(raw) -> A(raw), B(raw). A cannot be overtaken by C.
     * Never pass a recovered job or an already published pair. */
    int second=lab_same_turn(lab_turns,front);
    if (front->token!=j->token || front->manual || !front->slot || front->slot==j->slot ||
        (!second && (studio_lab_burst!=1 || front->ready_bytes || front->restart ||
                     front->ticket_version!=2 || front->cr_mode!=1)))
    { sei(flags);return 0; }
    lab_queue[(h-1u)%LAB_QSIZE]=*front;
    *front=*j;
    front->ready_bytes=bytes;front->ready_sum=sum;
    lab_head=h-1u;
    sei(flags);
    struct lab_turn *t=lab_turns+second;
    t->slot=j->slot;t->token=j->token;t->sequence=j->sequence;t->seal=j->seal;
    t->since=now;
    t->metrics=lab_diag;
    return 1;
}

/* Keep one timing line per completed photo. Time serving the other
 * frame is waiting, not CPU time, and is itemized separately. */
static int lab_join(const struct lab_request *j,unsigned now)
{
    for (int i=0;i<2;i++)
    {
        struct lab_turn *t=lab_turns+i;
        if (!lab_same_turn(t,j)) continue;
        lab_diag=t->metrics;
        lab_diag.second_ms=now-t->since;
        lab_diag.pair_order=i+1;
        lab_diag.wait+=lab_diag.second_ms;
        t->slot=0;
        return 1;
    }
    return 0;
}
