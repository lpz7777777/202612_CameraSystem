/* SPDX-License-Identifier: GPL-2.0-or-later
 * A set bit i means two *logical* pages beginning at i can use one FIO
 * request. Prove shared ownership by construction, never by comparing
 * two heap addresses. Keep the bitmap immutable until the entire batch
 * has been consumed or abandoned. No new buffers, transfers <= 128 KiB.
 */
static unsigned cr_pair_map(struct cr_job *c,unsigned count,int verify)
{
#ifdef S28_CR_TRACE
    if (count<2 || studio_lab_io || c->shot->restart==4 || lab_diag.cr_trimmed ||
        lab_diag.cr_max_io_us>=100000u || c->cap>65536u) return 0;
    /* The mandatory pair is one allocation unless cr_pair fell back to
     * two. On readback, B is reserved for the candidate, so never join
     * A and B. The final two borrowed pages have one lease. */
    unsigned map=(!c->split && !verify);
    if (c->loan && c->loan+1u<count+(unsigned)verify)
        map|=1u<<(c->loan-verify);
    if (map) lab_diag.cr_stop|=64u;
    return map;
#else
    (void)c;(void)count;(void)verify;
    return 0;
#endif
}
