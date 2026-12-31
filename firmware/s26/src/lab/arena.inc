/* SPDX-License-Identifier: GPL-2.0-or-later
 * Only the JPEG worker owns this state. A temporary shooting allocation
 * must never survive a release into Canon menus or LV. IJG absolute
 * pointers never move, including across filter checkpoint / resume. */
#define LAB_COMPACT (256u*1024u)
#define LAB_HALF    (128u*1024u)
extern int studio_lab_max_region(void);
struct lab_arena {void *first,*second;unsigned bytes;};
static void lab_arena_drop(struct lab_arena *p)
{
    free(p->second);
    free(p->first);
    *p=(struct lab_arena){0};
}
static void *lab_aligned(void *p)
{
    return (void *)(((uintptr_t)p+7)&~(uintptr_t)7);
}
/* Advisory only. mem.c checks the reserve again under its own lock. */
static int lab_fits_pin(unsigned bytes)
{
    return GetFreeMemForMalloc()>bytes+512u*1024u ||
        (GetFreeMemForAllocateMemory()>bytes+1024u*1024u+2048u &&
         studio_lab_max_region()>(int)(bytes+2048u));
}
static void *lab_pin(unsigned bytes)
{
    return lab_fits_pin(bytes)?studio_rt_alloc(ST_RT_LAB,bytes,MEM_LAB_PIN):0;
}
static int lab_arena_take(struct lab_arena *a,struct lab_arena *spare,int wide,
                          int *borrowed,unsigned *reused)
{
    unsigned n=wide?JS_ARENA_BYTES:LAB_COMPACT;
    if (spare->first && spare->bytes==n)
    {
        *a=*spare;
        *spare=(struct lab_arena){0};
        ++*reused;
        return 1;
    }
    lab_arena_drop(spare);
    a->bytes=n;
    a->first=lab_pin(n+8);
    if (!a->first && !wide)
    {
        a->first=lab_pin(LAB_HALF+8);
        if (a->first)
        {
            a->second=lab_pin(LAB_HALF+8);
            if (!a->second) {free(a->first);a->first=0;}
        }
    }
    if (!a->first)
    {
        /* The same small arena works from the temporary pool too.
         * A marker overflow is retried once through the wide path. */
        a->first=lab_alloc(n+8);
        if (!a->first) return 0;
        *borrowed|=1;
    }
    return 1;
}
