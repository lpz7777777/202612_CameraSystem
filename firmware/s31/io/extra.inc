/* SPDX-License-Identifier: GPL-2.0-or-later
 * Extra DMA pages are appended only after all heap-backed pages.
 * Never pass borrowed pointers to free(). No survivor across a wait,
 * hand-off to another task, rename, restart verification or cancellation. */
#ifdef S28_CR_TRACE
extern void *studio_cr_tail_take(unsigned bytes);
extern void studio_cr_tail_release(void);
static int cr_ui(void)
{
    return menu_shown || studio_menu_opening || studio_menu_returning ||
           studio_preview || lv || LV_PAUSED || studio_popup_active();
}
static void cr_unlend(struct cr_job *c)
{
    if (c->loan)
    {
        while (c->pages>c->loan) c->page[--c->pages]=0;
        c->loan=0;
        studio_cr_tail_release();
    }
}
static void cr_lend(struct cr_job *c)
{
    if (studio_lab_io || c->shot->restart==4 || c->loan || c->pages>=CR_PAGES ||
        job_user_pause || cr_ui() || !cr_running(c) || !rt_can_develop(0)) return;
    unsigned count=MIN(2u,CR_PAGES-c->pages);
    unsigned char *p=studio_cr_tail_take(count*c->cap);
    if (!p) return;
    c->loan=c->pages;
    if (cr_ui() || job_user_pause || !cr_running(c) || !rt_can_develop(0))
    {
        cr_unlend(c);
        return;
    }
    for (unsigned i=0;i<count;i++) c->page[c->pages++]=p+i*c->cap;
    if (!(lab_diag.cr_stop&32u)) lab_diag.cr_batch=c->pages;
    lab_diag.cr_stop|=32u;
}
static int cr_yield_canvas(struct cr_job *c) { return c->loan && cr_ui(); }
#else
#define cr_unlend(c) ((void)0)
#define cr_yield_canvas(c) 0
#endif
