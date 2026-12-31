/* SPDX-License-Identifier: GPL-2.0-or-later
 * Offline numerical comparison. Avoid exporting any photograph or image data.
 * C stream processing limits the pair of engines to two work areas. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include <dlfcn.h>
#include "color.h"

enum { W=5184, H=3456, RGB=W*3, LINES=128 };
struct engine {
    unsigned (*size)(unsigned,unsigned);
    int (*init)(void *,unsigned,const void *,unsigned,unsigned,unsigned,unsigned);
    int (*row)(void *,const unsigned char *,unsigned char *);
    unsigned bytes,done;
    void *work;
    unsigned char output[LINES][RGB];
};

static void load(struct engine *e,const char *path)
{
    void *h=dlopen(path,RTLD_LOCAL|RTLD_NOW);
    assert(h);
    e->size=dlsym(h,"film_workspace");
    e->init=dlsym(h,"film_init");
    e->row=dlsym(h,"film_row");
    assert(e->size && e->init && e->row);
    e->bytes=e->size(W,H);
    e->work=malloc(e->bytes);
    assert(e->work);
}

int main(int argc,char **argv)
{
    assert(argc==3);
    static struct engine engine[2];
    load(&engine[0],argv[1]);
    load(&engine[1],argv[2]);
    /* Windows GDI decoded BGR24 on stdin. Swap channels for both processors. */
    unsigned char *rgb=malloc(RGB*H);
    assert(rgb && fread(rgb,RGB,H,stdin)==H);
    for (unsigned x=0;x<RGB*H;x+=3) {
        unsigned char b=rgb[x];
        rgb[x]=rgb[x+2]; rgb[x+2]=b;
    }
    static uint32_t aligned[(FILM_BIN_SIZE+3)/4];
    for (unsigned id=1;id<=10;++id) {
        char pack[80];
        snprintf(pack,sizeof(pack),"pack/%02u.BIN",id);
        FILE *f=fopen(pack,"rb");
        assert(f && fread(aligned,FILM_BIN_SIZE,1,f)==1);
        fclose(f);
        for (unsigned k=0;k<2;++k) {
            struct engine *e=&engine[k];
            e->done=0;
            assert(e->init(e->work,e->bytes,aligned,FILM_BIN_SIZE,id,W,H));
        }
        unsigned hist[256]={0}, n=0;
        for (unsigned y=0;n<H && y<2*H;++y) {
            for (unsigned k=0;k<2;++k) {
                struct engine *e=&engine[k];
                if (e->done>=H) continue;
                assert(e->done-n<LINES);
                int emitted=e->row(e->work,y<H ? rgb+y*RGB : NULL,e->output[e->done%LINES]);
                assert(emitted==0 || emitted==1);
                e->done+=emitted;
            }
            if (n<engine[0].done && n<engine[1].done) {
                const unsigned char *a=engine[0].output[n%LINES];
                const unsigned char *b=engine[1].output[n%LINES];
                for (unsigned x=0;x<RGB;++x) hist[abs((int)a[x]-b[x])]++;
                n++;
            }
        }
        assert(n==H);
        unsigned long long err=0,total=0;
        unsigned p99=0,worst=0;
        for (unsigned x=0;x<256;++x) {
            if (total*100<99ull*RGB*H) p99=x;
            total+=hist[x];
            err+=(unsigned long long)x*hist[x];
            if (hist[x]) worst=x;
        }
        printf("stock %02u: MAE %.5f, P99 %u, peak %u\n",id,(double)err/total,p99,worst);
        fflush(stdout);
        assert(total==RGB*H && err<total && p99<=5 && worst<32);
    }
    free(rgb);
    free(engine[0].work);
    free(engine[1].work);
    return 0;
}
