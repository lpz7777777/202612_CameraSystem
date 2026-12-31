/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
static unsigned counter,ref,lock,paused,num,bad,freed,fail;
static S sess;
static const char *where;
static unsigned reg39(unsigned p){
    if(p==PLAY+8 || p==AUX+44)return 0;
    if(p==PLAY+32)return lock;
    if(p==PLAY+44)return paused;
    if(p==REF)return ref;
    if(p>=AUX && p<AUX+36)return bad==9?1:7;
    return 1;
}
#define RAM(a) reg39(a)
static unsigned acquire(void){assert(ref==1 && !lock);lock=1;return PLAY+32;}
static void give(unsigned p){assert(p==PLAY+32 && lock==1);lock=0;}
static void dispose(unsigned p){assert(p==0x200 && !lock);freed++;}
static void open39(void){assert(!ref && paused==65536);ref=1;paused=0;}
static void close39(void){assert(ref && !paused && !lock && num==freed);ref=0;paused=65536;}
static void read39(const char *file,byte *buf,size_t n){
    FILE *f=fopen(file,"rb");assert(f);assert(fread(buf,1,n,f)==n);assert(fgetc(f)==EOF);fclose(f);
}
static unsigned send39(unsigned token,unsigned *a,notify cb,struct event39 *e){
    assert(token==PLAY+32 && lock && num==freed && ref==1 && !paused);
    char file[1024];
    struct addr39 *b=&sess.slab[num];
    if(num==0){
        assert(a[1]==JPG39 && a[2]==W39 && a[3]==H39 && a[5]==PTR(b->dst) && a[10]==56);
        snprintf(file,sizeof file,"%s/decode.uyvy",where);
        if(bad!=4)read39(file,b->dst,Y39);
    }else{
        assert(a[1]==PTR(b->src) && a[2]==W39 && a[6]==8 && a[11]==PTR(b->dst) && a[12]==409600);
        assert(a[13]==(num>10?num-10:0) && a[14]==2 && a[15]==PTR(&b->len));
        static byte data[P39];
        snprintf(file,sizeof file,"%s/%02u.uyvy",where,num);
        read39(file,data,sizeof data);assert(!memcmp(data,b->src,P39));
        b->len=bad==6?CAP39:600;
        b->dst[0]=b->dst[598]=255;b->dst[1]=216;b->dst[599]=bad==7?0:217;
    }
    if(bad==3)b->dst[-3]=1;
    num++;counter+=500;
    if(bad!=1)cb(e,bad==5?16:0);
    if(bad==2)cb(e,0);
    return 0x200;
}
static uintptr_t mockfn(unsigned a){
    switch(a){
        case 0xff23bb38:return (uintptr_t)acquire;
        case 0xff23bb5c:return (uintptr_t)give;
        case 0xff23b774:return (uintptr_t)dispose;
        case 0xff3fb664:return (uintptr_t)open39;
        case 0xff3fb680:return (uintptr_t)close39;
        case 0xff23b6f0:assert(num>0);return (uintptr_t)send39;
        case 0xff23b660:assert(num==0);return (uintptr_t)send39;
    }
    abort();
}
#define FN(a,t) ((t)mockfn(a))
