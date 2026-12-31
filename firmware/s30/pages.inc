/* SPDX-License-Identifier: GPL-2.0-or-later
 * The input page may have unread bytes. The output page may be used as
 * scratch only after a flush. Split pages always come from the pinned
 * DMA pool and are never parked/released independently of the stream. */
static void s30_drop(struct lab_io *io)
{
    if (io->separate) free(io->push);
    free(io->dma);
    io->separate=0;
    io->push=io->dma=0;
}

static int s30_take(struct lab_io *io)
{
    unsigned limit=MIN((unsigned)LAB_BLOCK,lab_chunk_cap());
    lab_diag.jp_region=MAX(0,studio_lab_max_region())>>10;
    lab_diag.jp_free=MAX(0,GetFreeMemForAllocateMemory())>>10;
    /* 56 KiB remains a whole number of 8 KiB JPEG callbacks. Explicit
     * caps keep their existing halving ladder. The region snapshot is
     * advisory. Only the actual allocator can grant or refuse a page. */
    for (unsigned n=limit; n>=JS_CHUNK_BYTES;
         n=(n==65536 && !studio_lab_io)?57344:n==57344?32768:n/2)
    {
        if (lab_abort(io->token)) return 0;
        io->capacity=n;
        int hole=studio_lab_max_region();
        if (hole<=(int)n+2048) {lab_diag.jp_denied|=1; continue;}
        if (hole>(int)(n*2)+2048)
        {
            io->dma=studio_rt_alloc(ST_RT_LAB,n*2,MEM_DMA|MEM_LAB_PIN);
            if (io->dma)
            {
                io->push=io->dma+n;
                lab_diag.jp_layout=1;
                return 1;
            }
            lab_diag.jp_denied|=2;
        }
        else lab_diag.jp_denied|=4;
        io->dma=studio_rt_alloc(ST_RT_LAB,n,MEM_DMA|MEM_LAB_PIN);
        if (!io->dma) {lab_diag.jp_denied|=8;continue;}
        if (!lab_abort(io->token))
            io->push=studio_rt_alloc(ST_RT_LAB,n,MEM_DMA|MEM_LAB_PIN);
        if (io->push)
        {
            io->separate=1;
            lab_diag.jp_layout=2;
            return 1;
        }
        lab_diag.jp_denied|=16;
        s30_drop(io);
    }
    lab_diag.jp_layout=3;
    return !lab_abort(io->token) && lab_pages(io);
}
