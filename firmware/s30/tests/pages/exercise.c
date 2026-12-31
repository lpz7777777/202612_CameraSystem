/* SPDX-License-Identifier: GPL-2.0-or-later
 * Read-only snapshot inputs. All FIO handles and writes are memory only. */
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <fcntl.h>

typedef struct { unsigned char *base; unsigned size, at, calls; } Span;
static Span source, output, recheck;
static unsigned char *load(const char *path,unsigned *size)
{
    FILE *f=fopen(path,"rb"); assert(f);
    assert(fseek(f,0,SEEK_END)==0);
    long n=ftell(f);assert(n>1024 && n<(1<<26));
    rewind(f);*size=n;
    unsigned char *b=malloc(n);assert(b);
    assert(fread(b,1,n,f)==(size_t)n && !fclose(f));return b;
}
#define FILE Span
#define MAX(a,b) ((a)>(b)?(a):(b))
#define MIN(a,b) ((a)<(b)?(a):(b))
#define JS_CHUNK_BYTES 8192u
enum { ST_RT_LAB=21, MEM_LAB=1,MEM_DMA=2,MEM_LAB_PIN=4 };
static unsigned cancelled, bad_read, bad_verify, bad_write, bad_open, opened, yield_once;
static unsigned attempts, cancel_at, deny, live, reserves;
static int lab_stage, studio_lab_io, hole;
static struct {
    unsigned max_io_us,rd,wr,read_us,write_us;
    unsigned jp_region,jp_free,jp_layout,jp_denied,jp_reads,jp_writes,jp_checks;
} lab_diag;
static struct block {unsigned char *ptr; unsigned bytes;} pool[2];
static int studio_lab_max_region(void){return hole;}
static int GetFreeMemForAllocateMemory(void){return 3<<20;}
static unsigned char *studio_rt_alloc(int owner,unsigned n,unsigned flags)
{
    assert(owner==ST_RT_LAB && live<2 && attempts<31 && n && !(n%JS_CHUNK_BYTES));
    if(flags==(MEM_LAB|MEM_DMA)) {assert(n==2*JS_CHUNK_BYTES && !live);++reserves;}
    else assert(flags==(MEM_LAB_PIN|MEM_DMA) && n+2048u<(unsigned)hole);
    if(++attempts==cancel_at) cancelled=1;
    if(deny&(1u<<(attempts-1))) return NULL;
    unsigned i=!!pool[0].ptr;
    assert(!pool[i].ptr);
    pool[i]=(struct block){malloc(n),n};
    assert(pool[i].ptr);++live;
    return pool[i].ptr;
}
static void tracked_free(void *ptr)
{
    if(!ptr) return;
    unsigned i=ptr!=pool[0].ptr;
    assert(live && ptr==pool[i].ptr);
    pool[i]=(struct block){0};--live;
    free(ptr);
}
static void page(const void *ptr,unsigned len)
{
    for(unsigned i=0;i<2;i++){
        const struct block *b=&pool[i];
        if(!b->ptr) continue;
        if((ptr==b->ptr && len<=b->bytes) ||
           (live==1 && ptr==b->ptr+b->bytes/2 && len<=b->bytes/2)) return;
    }
    assert(0 && "FIO outside a live DMA allocation");
}
static int lab_abort(unsigned token){return token!=1 || cancelled;}
static int lab_pause(unsigned token,int writing){assert(!writing);return !lab_abort(token);}
static int lab_yield_needed(void){unsigned y=yield_once;yield_once=0;return y;}
static unsigned get_us_clock(void){static unsigned t;return ++t;}
static unsigned get_ms_clock(void){return 0;}
static void lab_power_tick(unsigned t){(void)t;}
static int lab_sized(const char *name,unsigned size){return !strcmp(name,"mem")&&size==output.at;}
static Span *FIO_OpenFile(const char *name,unsigned flags)
{
    assert(flags==(O_RDONLY|O_SYNC) && !strcmp(name,"mem") && !opened);
    if(bad_open) return NULL;
    opened=1;recheck=(Span){output.base,output.at,0,0};
    return &recheck;
}
static void FIO_CloseFile(Span *s){assert(s==&recheck && opened);opened=0;}
static int FIO_ReadFile(Span *s,void *buf,unsigned len)
{
    assert(s==&source || (s==&recheck && opened));
    page(buf,len);++s->calls;
    if(s==&source && bad_read) return -1;
    len=MIN(len,s->size-s->at);
    if(s==&recheck && bad_verify && s->calls==2) --len;
    memcpy(buf,s->base+s->at,len);
    s->at+=len;return len;
}
static int FIO_WriteFile(Span *s,const void *buf,unsigned len)
{
    assert(s==&output && s->size-s->at>=len);
    page(buf,len);++s->calls;
    if(bad_write) return len-1;
    memcpy(s->base+s->at,buf,len);s->at+=len;return len;
}
static unsigned lab_sum(unsigned,const unsigned char *,unsigned);
#define free tracked_free
#include "abi.inc"
#undef free

static struct lab_io setup(int region,int cap,unsigned failures)
{
    assert(!live && !opened && !pool[0].ptr && !pool[1].ptr);
    memset(&lab_diag,0,sizeof(lab_diag));
    cancelled=cancel_at=attempts=reserves=yield_once=0;
    bad_read=bad_write=bad_verify=bad_open=lab_stage=0;
    deny=failures;hole=region;studio_lab_io=cap;
    source.at=source.calls=output.at=output.calls=0;
    return (struct lab_io){.in=&source,.out=&output,.token=1,.measure=1,.checksum=2166136261u};
}
static void layout(struct lab_io *io,unsigned cap,unsigned mode)
{
    assert(io->capacity==cap && io->dma && io->push && io->dma!=io->push);
    assert(lab_diag.jp_region==(unsigned)MAX(0,hole)/1024 && lab_diag.jp_free==3072);
    assert(lab_diag.jp_layout==mode && io->separate==(mode==2) && live==1+(mode==2));
    assert(!!(io->borrowed&2)==(mode==3) && reserves==(mode==3));
    assert(pool[0].ptr==io->dma && pool[0].bytes==cap*(mode==2?1:2));
    if(mode==2) assert(pool[1].ptr==io->push && pool[1].bytes==cap);
    else assert(io->push==io->dma+cap);
}
static void done(struct lab_io *io)
{
    s30_drop(io);s30_drop(io);
    assert(!io->dma && !io->push && !io->separate && !live && !opened);
}
static void allocations(void)
{
    enum { large=131072+2049, medium=65536+2049 };
    struct test {int hole,cap;unsigned deny,kib,mode,mask,count;} cases[]={
        {large,0,0,64,1,0,1}, {large-1,0,0,64,2,4,2},
        {medium-1,0,0,56,2,5,2}, {medium-1,4,0,32,2,5,2},
        {large,0,1,64,2,2,3}, {large,0,3,56,1,10,3},
        {large,0,5,56,1,18,4}, {medium,0,2,56,2,20,4},
        {medium,4,2,32,1,20,3}, {-1,0,0,8,3,1,1},
        {large,0,1023,8,3,10,11},
        {large,1,0,8,1,0,1}, {large,2,0,16,1,0,1},
        {large,3,0,32,1,0,1}, {large,4,0,64,1,0,1}
    };
    for(unsigned i=0;i<sizeof(cases)/sizeof(*cases);i++){
        const struct test t=cases[i];
        struct lab_io io=setup(t.hole,t.cap,t.deny);
        assert(s30_take(&io));layout(&io,1024*t.kib,t.mode);
        assert(lab_diag.jp_denied==t.mask && attempts==t.count);
        done(&io);
    }
    struct lab_io io=setup(large,0,~0u);
    assert(!s30_take(&io) && attempts==11 && reserves==1);done(&io);
    io=setup(large,0,0);cancelled=1;
    assert(!s30_take(&io) && !attempts);done(&io);
    io=setup(medium,0,0);cancel_at=1;
    assert(!s30_take(&io) && attempts==1 && !live);done(&io);
    puts("PASS allocations: 15 paths, all denied, cancellation before and between pages");
}
static void faults(void)
{
    unsigned char buf[8193]={255,216},dst[8193];
    buf[8191]=255;buf[8192]=217;
    source=(Span){.base=buf,.size=sizeof(buf)};
    output=(Span){.base=dst,.size=sizeof(dst)};
    for(unsigned mode=1;mode<=3;mode++){
        struct lab_io io=setup(mode==1?20000:mode==2?12000:0,1,0);
        assert(s30_take(&io));layout(&io,8192,mode);
        assert(lab_write(&io,buf,sizeof(buf))==sizeof(buf) && lab_flush(&io));
        assert(lab_check_file(&io,"mem"));  /* final marker spans two reads */
        dst[312]^=1;assert(!lab_check_file(&io,"mem"));dst[312]^=1;
        for(unsigned i=0;i<sizeof(buf);i+=8192){
            dst[i]^=1;io.checksum=lab_sum(2166136261u,dst,sizeof(buf));
            assert(!lab_check_file(&io,"mem"));dst[i]^=1;
        }
        io.checksum=lab_sum(2166136261u,dst,sizeof(buf));
        bad_verify=1;assert(!lab_check_file(&io,"mem"));bad_verify=0;
        bad_open=1;assert(!lab_check_file(&io,"mem"));bad_open=0;
        --output.at;assert(!lab_check_file(&io,"mem"));++output.at;
        cancelled=1;
        assert(!lab_check_file(&io,"mem") && lab_read(&io,dst,1024)<0 && lab_write(&io,buf,1024)<0);
        cancelled=0;
        if(mode==3){
            yield_once=1;assert(lab_check_file(&io,"mem") && live==1 && reserves==2);
            yield_once=1;deny=~0u;
            assert(!lab_check_file(&io,"mem") && io.error==6 && lab_stage==62 && !live);
        }
        done(&io);
        io=setup(mode==1?20000:mode==2?12000:0,1,0);
        assert(s30_take(&io));bad_read=1;
        assert(lab_read(&io,dst,1024)<0 && io.error==7);
        io.error=0;bad_write=1;
        assert(lab_write(&io,buf,8192)<0 && io.error==7);
        done(&io);
    }
    puts("PASS file faults: bad markers, checksum/size mismatch, open/short I/O, cancel, borrowed yield and denial");
}
/* Exercise the park/resume contract, not Canon's scheduler or LUT loader.
 * Only output may be overwritten after a partial flush. On resume the file
 * offset includes the unread data still resident in the pinned input page. */
static void scratch(void)
{
    enum { bytes=65573 };
    unsigned char src[bytes],dst[bytes],part[JS_CHUNK_BYTES];
    for(unsigned i=0;i<bytes;i++) src[i]=(i*73)^(i>>8);
    src[0]=src[bytes-2]=255;src[1]=216;src[bytes-1]=217;
    source=(Span){.base=src,.size=bytes};
    output=(Span){.base=dst,.size=bytes};
    for(unsigned k=0;k<5;k++){
        unsigned cap=k<2?65536:k<4?57344:8192,mode=k==4?3:k%2+1;
        struct lab_io io=setup(mode==3?0:mode==1?135000:cap+2049,0,k==2?3:0);
        assert(s30_take(&io));layout(&io,cap,mode);
        int n=lab_read(&io,part,1901);
        assert(n==1901 && !memcmp(part,src,n));
        assert(lab_write(&io,part,n)==n && lab_flush(&io));
        assert(!io.pending && io.readpos==source.at && io.have==io.readpos-n);
        memset(io.push,0xbc,cap);
        if(mode==3){
            assert(!io.have);
            s30_drop(&io);assert(lab_pages(&io));
        }
        source.at=io.readpos;
        memset(io.push,0xa7,cap);
        for(unsigned at=n;at<bytes;at+=n){
            n=lab_read(&io,part,sizeof(part));
            assert(n>0 && at+n<=bytes && !memcmp(part,src+at,n));
            assert(lab_write(&io,part,n)==n);
        }
        assert(lab_flush(&io) && lab_check_file(&io,"mem") && !memcmp(src,dst,bytes));
        done(&io);
    }
    puts("PASS scratch reuse: 56/64 KiB pinned input survives partial flush, 8 KiB borrowed resume");
}
static void replay(unsigned id,unsigned cap,unsigned mode,const unsigned char *expected,int irregular)
{
    int region=mode==3?10240:mode==1?131072+2049:cap+2049;
    int setting=cap>=57344?0:cap==32768?3:cap==16384?2:1;
    struct lab_io io=setup(region,setting,mode==1 && cap==57344?3:0);
    unsigned ident=0;
    io.identity=&ident;io.borrowed=irregular;
    assert(s30_take(&io));layout(&io,cap,mode);assert((io.borrowed&1)==irregular);
    unsigned char dst[JS_CHUNK_BYTES];
    unsigned a=0,b=0,max=irregular?8057:JS_CHUNK_BYTES;
    memset(output.base,0,output.size);
    while(a<source.size || b<output.size){
        if(a<source.size){
            int got=lab_read(&io,dst,max);
            assert(got>0 && got<=(int)max && a+(unsigned)got<=source.size);
            assert(!memcmp(dst,source.base+a,got));a+=got;
        }
        if(b<output.size){
            unsigned n=MIN(output.size-b,irregular?cap+17:JS_CHUNK_BYTES);
            assert(lab_write(&io,expected+b,n)==(int)n);b+=n;
        }
    }
    assert(ident==lab_sum(2166136261u,source.base,1024));
    assert(lab_flush(&io) && !io.have && !io.pending && io.readpos==source.size);
    assert(!memcmp(output.base,expected,output.size));
    assert(io.written==output.size && lab_diag.wr==output.size && lab_diag.rd==source.size);
    assert(lab_check_file(&io,"mem"));
    unsigned read_cap=mode==3?max:cap;
    assert(source.calls==(source.size+read_cap-1)/read_cap);
    assert(output.calls==(output.size+cap-1)/cap && recheck.calls==output.calls);
    assert(lab_diag.jp_reads==source.calls && lab_diag.jp_writes==output.calls &&
           lab_diag.jp_checks==recheck.calls);
    if(!irregular)printf("%u,%u,%u,%u,%u,%u,%u,%u\n",id,cap/1024,mode,source.calls,
                         output.calls,recheck.calls,source.size,output.size);
    done(&io);
}
int main(int argc,char **argv)
{
    if(argc==1){allocations();faults();scratch();return 0;}
    assert(argc==4);unsigned id=atoi(argv[1]);
    source.base=load(argv[2],&source.size);
    unsigned char *expected=load(argv[3],&output.size);
    output.base=malloc(output.size);assert(output.base);
    const unsigned sizes[]={64,56,32,16,8};
    for(int v=0;v<=1;v++){
        for(unsigned i=0;i<sizeof(sizes)/sizeof(*sizes);i++)
            for(unsigned m=1;m<=2;m++) replay(id,1024*sizes[i],m,expected,v);
        replay(id,8192,3,expected,v);
    }
    free(source.base);free(output.base);free(expected);return 0;
}
