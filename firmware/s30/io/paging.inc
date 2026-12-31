/* SPDX-License-Identifier: GPL-2.0-or-later
 * The JPEG worker has already closed both files and released the decoder.
 * A retained JPEG arena is cacheable, never alias its pages for FIO.
 * Only a fresh pinned DMA allocation may be used by the card driver. */
#ifdef S28_CR_TRACE
static void cr_fill(struct cr_job *c,int allow_reclaim)
{
    unsigned n=c->cap;
    for (;;)
    {
        if (c->pages==CR_PAGES) { lab_diag.cr_stop|=1; break; }
        if (!cr_running(c) || job_user_pause || !rt_can_develop(0))
        { lab_diag.cr_stop|=16; break; }
        int heap=GetFreeMemForAllocateMemory(), region=studio_lab_max_region();
        int floor=1536*1024+4096;
        unsigned reason=(heap<=floor+(int)n?2u:0u) | (region<=(int)n+2048?4u:0u);
        if (reason)
        {
            lab_diag.cr_stop|=reason;
            /* Drop at most one expendable 256 KiB stream, and only if two
             * more pages should fit. Never evict the LUT for read-ahead.
             * Explicit chunk settings keep the original cache policy. */
            if (!allow_reclaim || studio_lab_io || c->pages>4 || n<32768u ||
                !lab_spare.stream.first || lab_spare.stream.bytes!=LAB_COMPACT ||
                heap<=floor+(int)(2*n)+4096-(int)LAB_COMPACT) break;
            lab_diag.cr_reclaim=LAB_COMPACT/1024;
            lab_arena_drop(&lab_spare.stream);
            allow_reclaim=0;
            continue; /* admission and both heap limits are rechecked */
        }
        unsigned char *page=studio_rt_alloc(ST_RT_LAB,n,MEM_DMA|MEM_LAB_PIN);
        if (!page) { lab_diag.cr_stop|=8; break; }
        c->page[c->pages++]=page;
    }
}
#endif
static void cr_expand(struct cr_job *c)
{
#ifdef S28_CR_TRACE
    int heap=GetFreeMemForAllocateMemory(), region=studio_lab_max_region();
    lab_diag.cr_free=heap>0?(unsigned)heap>>10:0;
    lab_diag.cr_region=region>0?(unsigned)region>>10:0;
    cr_fill(c,1);
    lab_diag.cr_batch=c->pages;
#else
    (void)c;
#endif
}

static void cr_reduce(struct cr_job *c,unsigned reason)
{
#ifdef S28_CR_TRACE
    lab_diag.cr_trimmed|=reason;
#else
    (void)reason;
#endif
    cr_trim(c);
}
