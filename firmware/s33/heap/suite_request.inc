/* SPDX-License-Identifier: GPL-2.0-or-later
 * RscMgr may answer after the caller's 100 ms wait. On this single-core
 * model we can transfer ownership with a bounded IRQ critical section.
 * Never hold that section across a call to DryOS. Requests are serialized
 * by mem_sem; delayed callbacks run independently on RscMgr.
 */
enum { SR_FREE, SR_BUSY, SR_CANCELLED, SR_READY };
struct suite_request {
    unsigned state;
    struct memSuite *suite;
};
static volatile struct suite_request suite_requests[4];

static void allocCBR(unsigned int priv, struct memSuite *suite)
{
    volatile struct suite_request *slot = (volatile struct suite_request *)(uintptr_t)priv;
    unsigned key = cli();
    unsigned state = slot->state;
    if (state == SR_BUSY)
    {
        slot->suite = suite;
        slot->state = SR_READY;
    }
    else if (state == SR_CANCELLED)
        slot->state = SR_FREE;
    sei(key);
    if (state == SR_BUSY)
        give_semaphore_nc(alloc_sem);
    else if (state == SR_CANCELLED && suite)
        FreeMemoryResource(suite, freeCBR_nowait, 0);
}

static REQUIRES(mem_sem) struct memSuite *suite_request(size_t size, int contiguous)
{
    if (!alloc_sem || !free_sem) return NULL;
    volatile struct suite_request *slot = NULL;
    unsigned key = cli();
    for (unsigned i = 0; i < sizeof(suite_requests)/sizeof(suite_requests[0]); i++)
        if (suite_requests[i].state == SR_FREE)
        {
            slot = &suite_requests[i];
            slot->state = SR_BUSY;
            break;
        }
    sei(key);
    /* A missing callback quarantines its slot; never recycle a live token. */
    if (!slot) return NULL;
    if (contiguous)
        AllocateContinuousMemoryResource(size, allocCBR, (unsigned int)(uintptr_t)slot, 0x50);
    else
        AllocateMemoryResource(size, allocCBR, (unsigned int)(uintptr_t)slot, 0x50);
    for (;;)
    {
        int expired = take_semaphore_nc(alloc_sem,100);
        key = cli();
        if (slot->state == SR_READY)
        {
            /* The callback may publish just as the wait expires. Take the
             * result even then. A delayed wake can't supply a stale suite. */
            struct memSuite *suite = slot->suite;
            slot->suite = NULL;
            slot->state = SR_FREE;
            sei(key);
            if (suite) ASSERT((int)size <= suite->size);
            return suite;
        }
        if (expired) slot->state = SR_CANCELLED;
        sei(key);
        if (expired) return NULL;
        /* A delayed wake from an earlier request. Await this slot. */
    }
}
