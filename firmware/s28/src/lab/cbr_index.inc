/* SPDX-License-Identifier: GPL-2.0-or-later
 * After module startup, two words per built-in CBR select its owners.
 * This table deliberately contains no function or module addresses.
 * The original dispatchers still check validity, consult live ctx and
 * preserve callback order, stop semantics and grouped-wheel handling.
 */
#if MODULE_COUNT_MAX > 64
#error Revisit CBR bitset width
#endif
static uint32_t cbr_index[CBR_RAW_INFO_UPDATE + 1][2];
static volatile unsigned cbr_index_ready;

static void cbr_index_build(void)
{
    /* module_load_task runs once. Build only after every init returns. */
    for (int mod = 0; mod < MODULE_COUNT_MAX; mod++)
    {
        if (!module_list[mod].valid || module_list[mod].error) continue;
        module_cbr_t *cbr = module_list[mod].cbr;
        for (; cbr && cbr->name; cbr++)
        {
            unsigned type = cbr->type;
            if (type > CBR_RAW_INFO_UPDATE) continue;
            uint32_t bit = 0x80000000u >> (mod & 31);
            cbr_index[type][mod >> 5] |= bit;
            /* Interleaved portable and raw handlers must run in module order. */
            if (type == CBR_KEYPRESS_RAW) cbr_index[CBR_KEYPRESS][mod >> 5] |= bit;
        }
    }
    /* Single-core ARM946E-S, immutable index after publication. */
    __asm__ volatile("" ::: "memory");
    cbr_index_ready = 1;
}

static __attribute__((noinline)) int cbr_index_next(unsigned type, unsigned first)
{
    /* Startup, shutdown and extension event IDs use the original scan. */
    if (!cbr_index_ready || type > CBR_RAW_INFO_UPDATE || first >= MODULE_COUNT_MAX)
        return first;
    __asm__ volatile("" ::: "memory");
    uint32_t bits = cbr_index[type][first >> 5] & (~0u >> (first & 31));
    if (!bits && first < 32)
    {
        bits = cbr_index[type][1];
        first = 32;
    }
    return bits ? (first & ~31u) + __builtin_clz(bits) : MODULE_COUNT_MAX;
}

#define FOR_CBR_MODULES(kind) \
    for (int mod = cbr_index_next(kind, 0); module_list && mod < MODULE_COUNT_MAX; \
         mod = cbr_index_next(kind, mod + 1))
