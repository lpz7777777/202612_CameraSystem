/* SPDX-License-Identifier: GPL-2.0-or-later
 * 700D.115 only. Task context. Do not call from a callback, IRQ or an
 * allocation path already holding mem_sem. No allocations, no log I/O.
 */
static unsigned studio_small_peak;
int studio_heap_stat(unsigned *out)
{
    if (!out || !mem_sem || take_semaphore(mem_sem,1)) return 0;
    const volatile struct malloc_status *m =
        (const volatile struct malloc_status *)MALLOC_STRUCT_ADDR;
    /* Read just the counters on this single-core DryOS target. Never
     * walk, write or follow pointers into native allocator metadata. */
    unsigned key = cli();
    __asm__ volatile("" ::: "memory");
    unsigned total = m->total_size_external, used = m->used_size;
    unsigned count = m->used_count, peak = m->used_peak;
    __asm__ volatile("" ::: "memory");
    sei(key);
    if (used > total)
    {
        give_semaphore(mem_sem);
        return 0;
    }
    out[0] = total - used;
    out[1] = count;
    out[2] = peak;
    /* malloc backend only, including ML's front/back guards. */
    out[3] = allocators[0].mem_used;
    out[4] = allocators[0].num_blocks;
    out[5] = studio_small_peak;
    give_semaphore(mem_sem);
    return 1;
}
