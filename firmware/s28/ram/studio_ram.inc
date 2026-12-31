/* SPDX-License-Identifier: GPL-2.0-or-later
 * Included only in mem.c. Preserve the original slot numbers: the IDs
 * are embedded in allocation headers. Both history lengths are powers
 * of two. A SET bypass or unavailable storage leaves this bootstrap
 * active, never an unchecked pointer. */
#include "studio_ram.h"
static struct memcheck_entry early_checks[16];
static uint16_t early_history[64];
static struct memcheck_entry *memcheck_entries=early_checks;
static uint16_t *history=early_history;
static int history_index;
static unsigned check_count=COUNT(early_checks);
static unsigned history_mask=COUNT(early_history)-1;

struct studio_tables *studio_tables;
_Static_assert(MEMCHECK_ENTRIES==COUNT(studio_tables->checks),"audit slots");
_Static_assert(HISTORY_ENTRIES==COUNT(studio_tables->totals),"history size");
_Static_assert((HISTORY_ENTRIES & (HISTORY_ENTRIES-1))==0,"history mask");
_Static_assert((COUNT(early_history) & (COUNT(early_history)-1))==0,"early mask");

/* Single caller: my_big_init_task, after _mem_init, card detection and
 * SET bypass, before fonts, ML callbacks, property registration or user
 * tasks. Uses exactly one regular, checked allocation (never shoot_malloc).
 * memcheck_add records this request in the bootstrap array too. */
int studio_tables_init(void)
{
    if (studio_tables) return 1;
    struct studio_tables *p=__mem_malloc(sizeof(*p),MEM_LAB_PIN,__FILE__,__LINE__);
    if (!p) return 0;
    memset(p,0,sizeof(*p));
    take_semaphore(mem_sem,0);
    memcpy(p->checks,early_checks,sizeof(early_checks));
    /* Rotate a wrapped bootstrap log into chronological order. The next
     * history write must not overwrite any old sample. The entire prefix
     * may be zero on a host test, which is valid too. */
    unsigned next=history_index;
    for (unsigned i=0;i<COUNT(early_history);i++)
        p->totals[i]=early_history[(next+i)&history_mask];
    history_index=COUNT(early_history);
    history=p->totals;
    memcheck_entries=p->checks;
    history_mask=HISTORY_ENTRIES-1;
    check_count=MEMCHECK_ENTRIES;
    __asm__ volatile("" ::: "memory");
    studio_tables=p;
    give_semaphore(mem_sem);
    return 1;
}
