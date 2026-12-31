/* SPDX-License-Identifier: GPL-2.0-or-later
 * mem.c, inside the ML allocator lock. The 700D descriptor always survives
 * until memcheck_free. Count exactly the usable bytes, not the red zones.
 * A fallback to the photo pool is reported separately from regular heaps. */
static volatile unsigned studio_rt_pool_peak,studio_rt_blocks;
static void studio_account_memory(unsigned pool,unsigned n,int add)
{
    if (add)
    {
        ++studio_rt_blocks;
        if (pool==2) studio_rt_spare_bytes+=n;
        studio_rt_pool_peak=MAX(studio_rt_pool_peak,studio_rt_spare_bytes);
    }
    else
    {
        --studio_rt_blocks;
        if (pool==2) studio_rt_spare_bytes-=n;
    }
    studio_rt_live_bytes=rt_used;
}
unsigned studio_rt_photo_peak(void) { return studio_rt_pool_peak; }
unsigned studio_rt_block_count(void) { return studio_rt_blocks; }
