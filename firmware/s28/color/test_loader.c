/* SPDX-License-Identifier: GPL-2.0-or-later
 * Exercise the actual S28 worker loader and host codec with fake card I/O.
 * Compile with ASan, UBSan. Only the in-tree ten immutable test packs are read. */
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "color.h"
#include "resume.h"
#define MIN(a,b) ((a)<(b)?(a):(b))
#define JS_CHUNK_BYTES 8192u
#define O_RDONLY 0
#define O_SYNC 0
static unsigned pin_limit,alloc_limit,blocks,offset,calls,short_at,failed_at,attempt,stop_at;
static unsigned char file_data[FILM_BIN_SIZE],scratch[JS_CHUNK_BYTES];
static int lab_stopping(void) {return stop_at && calls>=stop_at;}
static int lab_sized(const char *p,unsigned n){return *p && n==FILM_BIN_SIZE;}
static void *take(unsigned n,unsigned lim)
{
    if (n>lim || ++attempt==failed_at) return 0;
    void *p=malloc(n);
    assert(p);
    blocks++;
    return p;
}
static void *lab_pin(unsigned n){return take(n,pin_limit);}
static void *lab_alloc(unsigned n){return take(n,alloc_limit);}
static void *lab_dma(void){return take(JS_CHUNK_BYTES,JS_CHUNK_BYTES);}
static void drop(void *p) {if(p){assert(blocks);blocks--;free(p);}}
static FILE *FIO_OpenFile(const char *name,int flags)
{
    assert(name && !flags);
    offset=calls=0;
    return stdin;
}
static int FIO_ReadFile(FILE *fp,unsigned char *io,int n)
{
    assert(fp==stdin && n>0 && n<=8192 && offset+n<=FILM_BIN_SIZE);
    if (++calls==short_at) return n-1;
    memcpy(io,file_data+offset,n);
    offset+=n;
    return n;
}
static void FIO_CloseFile(FILE *f){assert(f==stdin);}
#include "byte_sum.inc"
#define free drop
#include "lut.inc"
#undef free

static void verify_rgb(void *bin,unsigned id,unsigned w,unsigned h)
{
    unsigned n=film_workspace(w,h);
    uint8_t *a=malloc(n),*b=malloc(n),*x=malloc(3*w),*y=malloc(3*w);
    assert(a && b && x && y);
    assert(film_init(a,n,file_data,sizeof(file_data),id,w,h));
    assert(film_init(b,n,bin,lab_lut_len(bin),id,w,h));
    unsigned r=1,out=0;
    for (unsigned j=0;j<h*2 && out<h;j++) {
        if (j<h) for (unsigned i=0;i<3*w;i++) {
            r=r*1664525u+1013904223u;
            x[i]=y[i]=(unsigned char)(r>>24);
        }
        int rc=film_row(a,j<h?x:NULL,x);
        assert((rc==0 || rc==1) && film_row(b,j<h?y:NULL,y)==rc);
        if (rc) {assert(!memcmp(x,y,3*w));out++;}
    }
    assert(out==h);
    free(a);free(b);free(x);free(y);
}
int main(void)
{
    static const unsigned caps[]={240000,109544,45000,20000};
    static const unsigned counts[]={1,3,6,11};
    int stage,pin;
    for (unsigned look=1;look<=10;look++) {
        char name[40]; snprintf(name,sizeof(name),"pack/%02u.BIN",look);
        FILE *fp=fopen(name,"rb");assert(fp && fread(file_data,1,sizeof(file_data),fp)==sizeof(file_data));fclose(fp);
        unsigned sum=lab_sum(2166136261u,file_data,sizeof(file_data));
        for (unsigned i=0;i<4;i++) for (int sticky=0;sticky<=1;sticky++) {
            pin_limit=sticky ? caps[i] : 10000;
            alloc_limit=sticky ? 0 : caps[i];
            void *v=lab_get_lut(look,&stage,&pin,sticky?scratch:NULL);
            assert(v && pin==sticky && offset==sizeof(file_data) && calls==27);
            assert(lab_lut_parts(v)==counts[i] && lab_lut_sum(v)==sum);
            assert(!memcmp(v,file_data,64));
            verify_rgb(v,look,160,120);
            if (i==1 && sticky) verify_rgb(v,look,5184,67);
            if (i) {
                struct sf27_view *q=v;
                unsigned last=q->count-1,idx=q->planes[last]*SF27_PLANE-1;
                q->page[last][idx]^=1;
                assert(lab_lut_sum(v)!=sum);
                unsigned n=film_workspace(160,120);void *work=malloc(n);
                assert(!film_init(work,n,v,lab_lut_len(v),look,160,120));
                free(work);
            }
            lab_lut_free(v);assert(!blocks);
        }
    }
    pin_limit=20000;alloc_limit=0;
    for (failed_at=1;failed_at<=12;failed_at++) {
        attempt=0;
        assert(!lab_get_lut(10,&stage,&pin,scratch) && stage==63 && !pin && !blocks);
    }
    failed_at=0;
    for (short_at=1;short_at<=27;short_at++)
        assert(!lab_get_lut(10,&stage,&pin,NULL) && !pin && !blocks && stage==41);
    short_at=0;
    for (stop_at=1;stop_at<=26;stop_at++) {
        calls=0;
        assert(!lab_get_lut(10,&stage,&pin,scratch) && !pin && !blocks);
    }
    stop_at=calls=0;
    assert(!lab_get_lut(0,&stage,&pin,scratch) && !lab_get_lut(11,&stage,&pin,scratch));
    puts("PASS S28 loader: 10 stocks, 1/3/6/11 parts, 80 pinned + temporary runs, 12 OOM, 27 short reads, 26 interruptions, no leaks");
}
