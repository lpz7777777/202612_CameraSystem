/* SPDX-License-Identifier: GPL-2.0-or-later
 * 700D.115 FileCache. Task context only. No calls to DryOS, no locking,
 * traversal, freeing or writing through addresses in the target pools. */
#if !defined(CONFIG_700D_115) || MALLOC_STRUCT_ADDR != 0x4b908
#error "Unknown file cache"
#endif
#define C35_FN __attribute__((target("thumb"),noinline))
#define C35_RAM(a) ((const volatile unsigned *)(uintptr_t)(a))
/* 0x44c000 + 0x8f0000 bytes, 88-byte pool header, 12-byte sentinel.
 * Accept only allocated system blocks of the requested size, including
 * any 4/8/12 byte tail too small for the allocator to split off. */
static int C35_FN c35_object(unsigned addr, unsigned bytes, unsigned tag)
{
    if ((addr & 3u) || addr < 0x44c064u || addr > 0xd3bff4u - bytes) return 0;
    unsigned block = *C35_RAM(addr - 4u);
    return !(block & 3u) && block - (bytes+12u) <= 12u &&
           block <= 0xd3bff4u - (addr-12u) && *C35_RAM(addr) == tag;
}
static unsigned C35_FN c35_count(unsigned addr)
{
    if (!c35_object(addr,16,0xffa5b6f2u)) return ~0u;
    const volatile unsigned *list = C35_RAM(addr);
    unsigned a=list[1], b=list[2], n=list[3];
    if (!n) return a==addr+4 && b==a ? 0 : ~0u;
    /* Do not dereference either endpoint. They are 44-byte allocations
     * in the separate native pool. */
    unsigned low=(unsigned)(uintptr_t)_bss_end+24u;
    if (n>640 || (a==b)!=(n==1) || ((a|b)&7u) || a<low || b<low ||
        a>0x13f7b8u-44u || b>0x13f7b8u-44u) return ~0u;
    return n;
}
unsigned C35_FN studio_cache_counts(void)
{
    const volatile unsigned *pool=C35_RAM(0x44c000u);
    unsigned addr=*C35_RAM(0x23800u);
    if (*C35_RAM(0x244a4u)!=0x44c000u || pool[7]!=0x8f0000u ||
        pool[10]!=0x22d9bu || !c35_object(addr,28,0xffa5a872u)) return ~0u;
    const volatile unsigned *fc=C35_RAM(addr);
    unsigned cache=fc[5], creating=fc[6];
    if (cache==creating || fc[2]!=0x8eu) return ~0u;
    unsigned c=c35_count(cache), d=c35_count(creating);
    if (c>640 || d>640-c || c35_count(creating)!=d || c35_count(cache)!=c ||
        fc[5]!=cache || fc[6]!=creating || fc[2]!=0x8eu ||
        !c35_object(addr,28,0xffa5a872u) || *C35_RAM(0x23800u)!=addr) return ~0u;
    return c | (d<<16);
}
#undef C35_RAM
#undef C35_FN
