/* SPDX-License-Identifier: GPL-2.0-or-later
 * Exercise the release worker's allocation policy including partial failures. */
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum {JS_ARENA_BYTES=320*1024, ST_RT_LAB=3, MEM_LAB_PIN=8};
static unsigned regular, other, region, calls, fail, live, fallback, deny, sizes[5];
static unsigned GetFreeMemForMalloc(void){return regular;}
static unsigned GetFreeMemForAllocateMemory(void){return other;}
int studio_lab_max_region(void){return region;}
static void *make(unsigned n) {
    unsigned char *p=malloc(n+1); assert(p); ++live;
    return p+1; /* force worst-case header slop */
}
static void *studio_rt_alloc(int id,unsigned n,int flags) {
    assert(id==ST_RT_LAB && flags==MEM_LAB_PIN && calls<5);
    sizes[calls]=n;
    return (fail&(1u<<calls++))?NULL:make(n);
}
static void *lab_alloc(unsigned n) {
    assert(!live && !fallback);
    fallback=n;
    return deny?NULL:make(n);
}
static void release_block(void *p) {
    if(!p) return;
    assert(live);--live;
    free((unsigned char *)p-1);
}
#define free release_block
#include "../src/lab/arena.inc"
#undef free

static void start(unsigned memory,unsigned alloc,unsigned largest,unsigned mask) {
    assert(!live);
    regular=memory; other=alloc; region=largest; fail=mask;
    calls=deny=fallback=0;
}
static void use(struct lab_arena *p,int split,unsigned n) {
    assert(!!p->first && !!p->second==split && p->bytes==n);
    for(unsigned i=0;i<=split;i++) {
        unsigned char *raw=i?p->second:p->first, *ptr=lab_aligned(raw);
        assert(ptr==raw+7 && !((uintptr_t)ptr&7));
        memset(ptr,0x75,split?LAB_HALF:n);
    }
}
int main(void) {
    struct lab_arena a={0},s={0};
    unsigned hits=0; int borrowed=2;
    start(1024*1024,0,0,0);
    assert(lab_arena_take(&a,&s,0,&borrowed,&hits));
    assert(calls==1 && sizes[0]==LAB_COMPACT+8 && borrowed==2 && !hits);
    use(&a,0,LAB_COMPACT);
    s=a;a=(struct lab_arena){0};
    assert(lab_arena_take(&a,&s,0,&borrowed,&hits) && !s.first && hits==1 && calls==1);
    s=a;a=(struct lab_arena){0};
    assert(lab_arena_take(&a,&s,1,&borrowed,&hits) && live==1 && hits==1 && calls==2);
    use(&a,0,JS_ARENA_BYTES);
    lab_arena_drop(&a);
    start(0,2048*1024,190852,0);
    assert(lab_arena_take(&a,&s,0,&borrowed,&hits) && calls==2 && !fallback);
    assert(sizes[0]==LAB_HALF+8 && sizes[1]==LAB_HALF+8);
    use(&a,1,LAB_COMPACT);
    s=a;a=(struct lab_arena){0};
    assert(lab_arena_take(&a,&s,0,&borrowed,&hits) && !s.second && !s.first && hits==2);
    use(&a,1,LAB_COMPACT);
    lab_arena_drop(&a);
    for(unsigned mask=0;mask<8;mask++) {
        start(1024*1024,0,0,mask);borrowed=2;
        unsigned split=(mask==1), from_pool=(mask&1)&&!split;
        assert(lab_arena_take(&a,&s,0,&borrowed,&hits));
        assert(borrowed==(2|from_pool) && fallback==from_pool*(LAB_COMPACT+8));
        assert(live==1+split);
        use(&a,split,LAB_COMPACT);
        lab_arena_drop(&a);lab_arena_drop(&a);
    }
    for(int wide=0;wide<2;wide++) {
        start(512*1024+LAB_HALF+8,1024*1024+2048+LAB_HALF+8,190852,0);
        borrowed=2;
        assert(lab_arena_take(&a,&s,wide,&borrowed,&hits));
        assert(!calls && borrowed==3 && fallback==(wide?JS_ARENA_BYTES:LAB_COMPACT)+8);
        use(&a,0,fallback-8);
        lab_arena_drop(&a);
        start(0,2048*1024,190852,2);deny=1;borrowed=2;
        assert(!lab_arena_take(&a,&s,wide,&borrowed,&hits));
        assert(borrowed==2 && !live && !a.first && !a.second && calls==(wide?0:2));
        lab_arena_drop(&a);
    }
    assert(!live);
    puts("PASS compact, split, wide, spare reuse, reserve boundaries, alignment and failure cleanup");
}
