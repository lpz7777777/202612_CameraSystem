/* SPDX-License-Identifier: GPL-2.0-or-later
 * Same FNV-1a over every byte. Read an aligned DMA block just once.
 * ARMv5 little endian only; prefix and tail never read beyond the span. */
static __attribute__((noinline,optimize("O2"))) unsigned lab_sum(unsigned sum,const unsigned char *data,unsigned n)
{
#if defined(__arm__) && !defined(__thumb__) && defined(CONFIG_700D_115)
    while (n && ((uintptr_t)data&3))
    {
        sum=(sum^*data++)*16777619u;
        --n;
    }
    unsigned blocks=n>>4;
    if (blocks)
    {
        unsigned t;
#define STEP "mul %[s],%[t],%[prime]\n"
#define WORD(r) \
        "and %[t]," r ",#255\n" \
        "eor %[t],%[s],%[t]\n" STEP \
        "and %[t]," r ",#0xff00\n" \
        "eor %[t],%[s],%[t],lsr #8\n" STEP \
        "and %[t]," r ",#0xff0000\n" \
        "eor %[t],%[s],%[t],lsr #16\n" STEP \
        "eor %[t],%[s]," r ",lsr #24\n" STEP
        __asm__ volatile(
            "1: ldmia %[src]!,{r4-r7}\n"
            WORD("r4") WORD("r5") WORD("r6") WORD("r7")
            "subs %[count],%[count],#1\n"
            "bne 1b\n"
            : [s] "+&r"(sum),[src] "+&r"(data),[count] "+&r"(blocks),[t] "=&r"(t)
            : [prime] "r"(16777619u)
            : "r4","r5","r6","r7","cc","memory");
#undef STEP
#undef WORD
        n&=15;
    }
#endif
    while (n--) sum=(sum^*data++)*16777619u;
    return sum;
}
