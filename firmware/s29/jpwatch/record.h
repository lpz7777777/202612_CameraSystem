/* SPDX-License-Identifier: GPL-2.0-or-later
 * JP29. All fields fixed-width LE. A channel number is NOT a connection ID.
 * No raw addresses, task names, pixel bytes or pointers in this format. */
#define JP_TAG 0x3932504au
#define JP_VERSION 2
#define JP_US 2000u
#define JP_LIMIT 15000u
#define JP_ROWS 1024u
#define JP_MARKS 128u
#define JP_TIMER_MASK 0xfffffu
enum { JP_TIME=1, JP_MENU, JP_FULL, JP_SLOW, JP_TIMER, JP_TIMEOUT };
enum { JP_CLK=1, JP_RD=2, JP_WR=4, JP_ANOM=8, JP_CHANGED=16, JP_RD2=32, JP_WR2=64 };
struct jp_head {
    uint32_t tag, version, size, mode, period_us, limit, start_ms, span_ms;
    uint32_t reason, ticks, on, rd, wr, both, odd, late;
    uint32_t n, marks, missed, cost_sum, cost_max, gap_max, overrun, err;
    uint32_t row_limit, mark_limit, last_us, clk_edges, reads, rd2, wr2, sum;
};
struct jp_mark { uint32_t ms, tick, view, key; };
struct jp_row {
    uint32_t tick, us, state, input3, input5, output18, input6, output20;
    uint32_t rn, rb, ra, wn, wb, wa;
    uint32_t rn2, rb2, ra2, wn2, wb2, wa2;
};
struct jp_buf {
    struct jp_head h;
    struct jp_mark marks[JP_MARKS];
    struct jp_row rows[JP_ROWS];
};
_Static_assert(sizeof(struct jp_head)==128 && sizeof(struct jp_row)==80 &&
               sizeof(struct jp_mark)==16 && sizeof(struct jp_buf)==84096,"JP29 disk layout");
static uint32_t jp_bytes(struct jp_buf *p)
{
    return sizeof(*p) - (JP_ROWS - p->h.n)*sizeof(struct jp_row);
}
static uint32_t jp_sum(struct jp_buf *p)
{
    const unsigned char *b = (const unsigned char *)p;
    uint32_t h=2166136261u;
    for (unsigned i=0; i<jp_bytes(p); i++)
        if (i<124 || i>=128) h=(h^b[i])*16777619u;
    return h;
}
static void jp_mark(struct jp_buf *p, unsigned now, unsigned view, unsigned key)
{
    if (p->h.marks==JP_MARKS) { p->h.missed++;return; }
    struct jp_mark *m=&p->marks[p->h.marks++];
    m->ms=now-p->h.start_ms;
    m->tick=((volatile struct jp_head *)&p->h)->ticks;
    m->view=view;
    m->key=key;
}
struct jp_run {
    struct jp_buf *p;
    uint32_t prev, prev_clock, prev_us;
};
/* The IRQ is the only writer of rows. The worker owns the marks.
 * Even with no LCLK the deadline advances. At most seventeen shadow values
 * on an edge, every 8 ms active, or 20 ms idle. Coalesce identical idle snapshots to 200 ms. Never loop on hardware. */
static unsigned jp_sample(struct jp_run *run, unsigned now)
{
    struct jp_buf *p=run->p;
    struct jp_head *h=&p->h;
    unsigned gap=h->ticks ? ((now-run->prev_us)&JP_TIMER_MASK) : 0;
    if (gap>h->gap_max) h->gap_max=gap;
    if (gap>JP_US*2) h->late++;
    run->prev_us=now;
    h->ticks++;
    h->last_us+=gap;
    unsigned state=0;
    if (jp_clock()) {
        state=JP_CLK;
        unsigned r=jp_active(25), w=jp_active(18);
        unsigned r2=jp_active(13), w2=jp_active(20);
        h->on++;
        if ((r|w|r2|w2)&~1u) { state|=JP_ANOM;h->odd++; }
        if (r==1) { state|=JP_RD;h->rd++; }
        if (w==1) { state|=JP_WR;h->wr++; }
        if (r==1 && w==1) h->both++;
        if (r2==1) { state|=JP_RD2;h->rd2++; }
        if (w2==1) { state|=JP_WR2;h->wr2++; }
    }
    unsigned active=state&(JP_RD|JP_WR|JP_RD2|JP_WR2);
    if (h->ticks>1 && ((state^run->prev)&JP_CLK)) h->clk_edges++;
    if (h->ticks==1 || state!=run->prev ||
        h->ticks-run->prev_clock >= (active ? 4u : 10u)) {
        if (h->n>=JP_ROWS) return JP_FULL;
        struct jp_row *z=&p->rows[h->n++];
        *z=(struct jp_row){0};
        z->tick=h->ticks;z->us=h->last_us;z->state=state;
        if ((state&(JP_CLK|JP_ANOM))==JP_CLK && jp_clock()) {
            z->input3=jp_link(3);z->input5=jp_link(5);z->output18=jp_link(18);z->input6=jp_link(6);
            z->output20=jp_link(20);
            z->rn=jp_dim(25,12);z->rb=jp_dim(25,16);z->ra=jp_dim(25,20);
            z->wn=jp_dim(18,12);z->wb=jp_dim(18,16);z->wa=jp_dim(18,20);
            z->rn2=jp_dim(13,12);z->rb2=jp_dim(13,16);z->ra2=jp_dim(13,20);
            z->wn2=jp_dim(20,12);z->wb2=jp_dim(20,16);z->wa2=jp_dim(20,20);
            h->reads++;
            if (!jp_clock() || jp_active(25)!=!!(state&JP_RD) ||
                jp_active(18)!=!!(state&JP_WR) || jp_active(13)!=!!(state&JP_RD2) ||
                jp_active(20)!=!!(state&JP_WR2)) z->state|=JP_CHANGED;
        } else if (state&JP_CLK) z->state|=JP_CHANGED;
        run->prev_clock=h->ticks;
        if (!active && h->n>=2) {
            struct jp_row *a=z-1;
            /* Compare named fields. Don't assume array layout/aliasing. */
            if (z->tick-a->tick<100 && z->state==a->state &&
                z->input3==a->input3 && z->input5==a->input5 && z->input6==a->input6 &&
                z->output18==a->output18 && z->output20==a->output20 &&
                z->rn==a->rn && z->rb==a->rb && z->ra==a->ra &&
                z->wn==a->wn && z->wb==a->wb && z->wa==a->wa &&
                z->rn2==a->rn2 && z->rb2==a->rb2 && z->ra2==a->ra2 &&
                z->wn2==a->wn2 && z->wb2==a->wb2 && z->wa2==a->wa2)
                h->n--;
        }
    }
    run->prev=state;
    if (h->n==JP_ROWS) return JP_FULL;
    if (h->odd>=4) return JP_SLOW;
    return h->ticks>=JP_LIMIT ? JP_TIME : 0;
}
