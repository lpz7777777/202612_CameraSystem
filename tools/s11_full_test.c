/* SPDX-License-Identifier: GPL-2.0-or-later
 * Run via tools/s11_full_test.sh. Uses only in-memory JPEG destinations.
 * Exercise the same interleaving, delayed scanlines and in-place thumbnail
 * grading as firmware/s11/lab.inc. No camera file publication is simulated.
 */
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../firmware/s11/jpeg/jstream.h"
#include "../firmware/s11/color/color.h"

#define CHECK(q) do { if (!(q)) { \
    fprintf(stderr, "Failed at line %d (%s)\n", __LINE__, #q); exit(1); \
} } while (0)
enum { W=5184, H=3456, TW=160, TH=120, TN=TW*TH*3, LIMIT=40*1024*1024 };
struct stream {
    const unsigned char *source;
    size_t length, offset;
    unsigned char *dest;
    size_t used;
};

static unsigned char *load(const char *path, size_t *size)
{
    FILE *f=fopen(path,"rb");
    CHECK(f && !fseek(f,0,SEEK_END));
    long n=ftell(f);
    CHECK(n>0 && n<=LIMIT && !fseek(f,0,SEEK_SET));
    unsigned char *p=malloc(n);
    CHECK(p && fread(p,1,n,f)==(size_t)n && !fclose(f));
    *size=n;
    return p;
}

static int input(void *ctx, unsigned char *dst, unsigned n)
{
    struct stream *s=ctx;
    if (n>s->length-s->offset) n=(unsigned)(s->length-s->offset);
    memcpy(dst,s->source+s->offset,n);
    s->offset+=n;
    return n;
}

static int output(void *ctx, const unsigned char *src, unsigned n)
{
    struct stream *s=ctx;
    if (n>LIMIT-s->used) return 0;
    if (s->dest) memcpy(s->dest+s->used,src,n);
    s->used+=n;
    return n;
}

static uint64_t digest(uint64_t v,const unsigned char *data,size_t n)
{
    for (size_t i=0;i<n;i++) v=(v^data[i])*UINT64_C(1099511628211);
    return v;
}

static unsigned le16(const unsigned char *p) { return p[0]|(p[1]<<8); }
static unsigned le32(const unsigned char *p) { return le16(p)|(le16(p+2)<<16); }
static unsigned be16(const unsigned char *p) { return (p[0]<<8)|p[1]; }

/* Independent byte checks. The Canon thumbnail is the final item in the
 * EXIF segment. Only its JPEG extent and the IFD1 length field can change.
 * This includes a byte comparison of the maker notes and any XMP APP1. */
static unsigned check_exif(const struct stream *s)
{
    const unsigned char *a=s->source, *b=s->dest;
    size_t limit=s->length<s->used?s->length:s->used;
    CHECK(limit>32 && !memcmp(a,"\xff\xd8\xff\xe1",4));
    CHECK(!memcmp(a+6,"Exif\0\0II\x2a\0",10));
    unsigned end=4+be16(a+4);
    CHECK(end>26 && end<limit);
    unsigned main=le32(a+16);
    CHECK(main>=8 && main<end-18);
    unsigned pos=12+main;
    unsigned next=pos+2+12*le16(a+pos);
    CHECK(next<=end-4);
    unsigned dir=le32(a+next);
    CHECK(dir<=end-18);
    pos=12+dir;
    unsigned n=le16(a+pos), off=0, field=0;
    CHECK(pos+6+12*n<=end);
    for (unsigned i=0;i<n;i++) {
        unsigned at=pos+2+12*i;
        if (le16(a+at)==0x201) off=le32(a+at+8);
        if (le16(a+at)==0x202) field=at+8;
    }
    CHECK(off && off<=end-12 && field && field+4<=off+12);
    unsigned first=off+12, old=le32(a+field), len=le32(b+field);
    CHECK(old<=end-first && len>=4 && len<=old);
    CHECK(!memcmp(a,b,field));
    CHECK(!memcmp(a+field+4,b+field+4,first-field-4));
    CHECK(be16(b+first)==0xffd8 && be16(b+first+len-2)==0xffd9);
    CHECK(len!=old || memcmp(a+first,b+first,len));
    for (unsigned i=len;i<old;i++) CHECK(!b[first+i]);
    CHECK(!memcmp(a+first+old,b+first+old,end-first-old));
    while (end+4<=limit && be16(a+end)==0xffe1) {
        unsigned count=2+be16(a+end+2);
        CHECK(count>=4 && end+count<=limit && !memcmp(a+end,b+end,count));
        end+=count;
    }
    return len;
}

static void start(void *arena,struct stream *s,unsigned char *thumb)
{
    unsigned w=0,h=0;
    CHECK(js_open(arena,JS_ARENA_BYTES,input,output,s,&w,&h));
    CHECK(w==W && h==H && js_thumbnail_read(arena,thumb));
    CHECK(!s->used);
}

static void grade(void *arena,void *work,const unsigned char *bin,
                  unsigned id,unsigned char *pixels,int small)
{
    unsigned w=small?TW:W, h=small?TH:H, row=0;
    CHECK(film_init(work,film_workspace(w,h),bin,FILM_BIN_SIZE,id,w,h));
    for (unsigned y=0;y<2*h && row<h;y++) {
        if (!small && y<h) CHECK(js_read(arena,pixels));
        const unsigned char *src=y<h?pixels+(small?y*3*w:0):NULL;
        unsigned char *dst=pixels+(small?row*3*w:0);
        int r=film_row(work,src,dst);
        CHECK(r==0 || r==1);
        if (r) {
            if (!small) CHECK(js_write(arena,dst));
            row++;
        }
    }
    CHECK(row==h);
    if (small) CHECK(js_thumbnail(arena,pixels,w,h,3*w));
    else CHECK(js_finish(arena));
}

int main(int argc,char **argv)
{
    CHECK(argc==2);
    size_t size;
    unsigned char *src=load(argv[1],&size), *out=malloc(LIMIT);
    unsigned char *thumb=malloc(TN), *line=malloc(3*W);
    void *arena=malloc(JS_ARENA_BYTES);
    CHECK(film_workspace(W,H)>=film_workspace(TW,TH));
    void *work=malloc(film_workspace(W,H));
    CHECK(out && thumb && line && arena && work);
    uint64_t frames[10], thumbs[10];
    printf("source_bytes=%zu size=%ux%u thumbnail=%ux%u\n",size,W,H,TW,TH);
    for (unsigned id=1;id<=10;id++) {
        char path[80];
        snprintf(path,sizeof(path),"firmware/s11/color/pack/%02u.BIN",id);
        size_t n;
        unsigned char *bin=load(path,&n);
        CHECK(n==FILM_BIN_SIZE);
        struct stream s={.source=src,.length=size,.dest=out};
        start(arena,&s,thumb);
        grade(arena,work,bin,id,thumb,1);
        CHECK(!s.used);
        grade(arena,work,bin,id,line,0);
        CHECK(s.used>=4 && be16(out+s.used-2)==0xffd9);
        unsigned len=check_exif(&s);
        /* Reopen each result and decode both images. Discard the second
         * encoder's output but run js_finish to validate the input EOI. */
        struct stream verify={.source=out,.length=s.used};
        start(arena,&verify,thumb);
        uint64_t th=digest(0,thumb,TN), full=0;
        for (unsigned y=0;y<H;y++) {
            CHECK(js_read(arena,line));
            full=digest(full,line,3*W);
            CHECK(js_write(arena,line));
        }
        CHECK(js_finish(arena));
        for (unsigned j=0;j<id-1;j++) CHECK(full!=frames[j] && th!=thumbs[j]);
        frames[id-1]=full;
        thumbs[id-1]=th;
        printf("%02u bytes=%zu thumb_bytes=%u pixels=%016" PRIx64
               " thumb_pixels=%016" PRIx64 "\n",id,s.used,len,full,th);
        fflush(stdout);
        free(bin);
    }
    free(work); free(arena); free(line); free(thumb); free(out); free(src);
    puts("decoded=10 thumbnails=10 preserved_exif=10 distinct_main=10 distinct_thumbnails=10");
    return 0;
}
