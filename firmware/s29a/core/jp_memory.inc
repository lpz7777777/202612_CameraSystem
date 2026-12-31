/* SPDX-License-Identifier: GPL-2.0-or-later
 * ML allocator events only. Called under mem_sem, never from Canon callbacks. */
static unsigned jp_allocations, jp_releases, jp_pool_allocs, jp_pool_frees;
int studio_jp_memory(unsigned *out, unsigned words)
{
    if (!out || words < 10 || !mem_sem || take_semaphore(mem_sem,1)) return 0;
    unsigned used=0, blocks=0, photo=0;
    for (unsigned i=0;i<sizeof(allocators)/sizeof(allocators[0]);i++)
    {
        used += allocators[i].mem_used;
        blocks += allocators[i].num_blocks;
        if (i>=2) photo += allocators[i].mem_used;
    }
    out[3]=used; out[4]=blocks; out[5]=photo;
    out[6]=jp_allocations; out[7]=jp_releases;
    out[8]=jp_pool_allocs; out[9]=jp_pool_frees;
    give_semaphore(mem_sem);
    /* Native heap queries are point observations outside the ML lock. */
    out[0]=GetFreeMemForMalloc();
    out[1]=GetFreeMemForAllocateMemory();
    out[2]=GetMaxRegionForAllocateMemory();
    return 1;
}
