/* SPDX-License-Identifier: GPL-2.0-or-later
 * 700D.115. No allocations, interrupts masked, private locks or traversal of
 * object pointers. Run in task context. Only aggregate counters may escape.
 */
#if !defined(CONFIG_700D_115) || !defined(CONFIG_MALLOC_STRUCT_V2) || MALLOC_STRUCT_ADDR != 0x4b908
#error "Unknown native allocator"
#endif
extern uint32_t _bss_end[];
enum {
    H34_LIMIT = 0x13f7b8u,     /* observed pool end, below the ROM user-memory limit */
    H34_STEPS = 640u,
    H34_SUITE = 0x22da9u, H34_CHUNK = 0x22db2u
};

/* First and last words of these pairs are fixed function identities only.
 * A third, unknown table configuration invalidates the sample. */
static int __attribute__((target("thumb"))) h34_catalog(unsigned slot, unsigned alternative)
{
    const volatile unsigned *p = (const volatile unsigned *)(uintptr_t)slot;
    unsigned a = p[0], b = p[1];
    if (a == 0xff0c82e8u && b == 0xff0c8340u) return 1;
    if (a == alternative && b == alternative - 16) return 0;
    return -1;
}

static int __attribute__((target("thumb"),noinline)) h34_scan(unsigned *v)
{
    const unsigned base = (unsigned)(uintptr_t)_bss_end;
    const volatile struct malloc_status *m = (const volatile struct malloc_status *)MALLOC_STRUCT_ADDR;
    const volatile unsigned *tags = (const volatile unsigned *)0x244ac;
    const volatile unsigned *region = (const volatile unsigned *)0x54820;
    /* Cross-check against the linker, the boot allocator, DryOS and region
     * header before accessing any pool bytes. Addition never uses a pointer
     * supplied by the allocator. Reject a second region or different ABI. */
    if ((base & 7) || base < 0x100000 || base >= H34_LIMIT - 24 ||
        region[0] != base || region[1] || tags[0] != H34_SUITE || tags[1] != H34_CHUNK ||
        (unsigned)(uintptr_t)m->next_block != base || m->total_size_internal != H34_LIMIT - base ||
        m->total_size_external != H34_LIMIT - base - 8 || m->unk_01 != 16 || m->unk_02 != 2)
        return 0;
    const volatile unsigned *pool = (const volatile unsigned *)(uintptr_t)base;
    if (pool[0] != H34_LIMIT - base || pool[1]) return 0;
    const unsigned live = m->used_count, used = m->used_size, total = H34_LIMIT - base - 8;
    const unsigned head = (unsigned)(uintptr_t)m->next_free_block;
    if (live > H34_STEPS || used > total || (used & 7) || used < 24 * live) return 0;
    int a = h34_catalog(0x31804, 0xff2cd428u), b = h34_catalog(0x31850, 0xff2dfd38u);
    if (a < 0 || b < 0) return 0;
    for (unsigned i = 0; i < 16; i++) v[i] = 0;
    v[0] = total - used;
    v[1] = live;
    v[2] = used;
    v[15] = (unsigned)a | ((unsigned)b << 1);
    unsigned pos = base + 8, next = head, available = 0, left = H34_STEPS;
    while (pos < H34_LIMIT)
    {
        if (!left-- || H34_LIMIT - pos < 24) return 0;
        const volatile unsigned *p = (const volatile unsigned *)(uintptr_t)pos;
        const unsigned n = p[0];
        if (n < 24 || (n & 7) || n > H34_LIMIT - pos) return 0;
        if (pos == next)
        {
            /* The ordered free list excludes stale signatures. Never follow
             * its next pointer, just compare with the linear walk. */
            next = p[1];
            if (next && next <= pos + n) return 0;
            available += n;
            v[9]++;
            if (n > v[10]) v[10] = n;
        }
        else
        {
            if (p[2] != pos + 8) return 0;
            unsigned tag = n >= 40 && n <= 72 ? p[4] : 0;
            if (tag == H34_SUITE && n <= 56) { v[3]++; v[4] += n; }
            else if (tag == H34_CHUNK && n >= 56) { v[5]++; v[6] += n; }
            else
            {
                v[7]++;
                v[8] += n;
                if (n <= 40) v[11]++;
                else if (n == 48) v[12]++;
                else if (n == 56) v[13]++;
                else if (n <= 80) v[14]++;
            }
        }
        pos += n;
        if (next && ((next & 7) || next < pos || next > H34_LIMIT - 24)) return 0;
    }
    return !next && pos == H34_LIMIT && available == v[0] &&
           v[3] + v[5] + v[7] == live && v[4] + v[6] + v[8] == used &&
           m->used_count == live && m->used_size == used &&
           (unsigned)(uintptr_t)m->next_free_block == head;
}

int studio_owned_stat(unsigned *out)
{
    unsigned first[16], second[16];
    if (!out || !h34_scan(first) || !h34_scan(second)) return 0;
    for (unsigned i = 0; i < 16; i++) if (first[i] != second[i]) return 0;
    for (unsigned i = 0; i < 16; i++) out[i] = first[i];
    return 1;
}
