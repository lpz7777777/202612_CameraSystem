/* SPDX-License-Identifier: GPL-2.0-or-later
 * WSL: python3 -B firmware/s28/test_storage.py. Adapted from S21.
 * Simulate card files, camera/UI state changes and a cold boot. All file
 * operations are in memory. Only the source LUT assets are read from disk. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr,"Line %d: %s\n",__LINE__,#x); exit(1); } } while(0)
#define LAB_QSIZE 32
#define JPG "B:/DCIM/100CANON/IMG_3140.JPG"
#define RAW "B:/DCIM/100CANON/IMG_3140.CR2"
#define NEXT "B:/DCIM/100CANON/IMG_3141.JPG"
#define BAK "ML/FILM/BACKUP/100CANON/IMG_3140.JPG"
#define BRAW "ML/FILM/BACKUP/100CANON/IMG_3140.CR2"
#define PND "ML/FILM/Q0000001.PND"
#define JOK "ML/FILM/Q0000001.JOK"

enum { ST_RT_LAB=1,MEM_DMA=2,MEM_LAB_PIN=4 };
struct card_info {const char *drive_letter;};
struct lab_request {
    int id,manual;
    unsigned token,enqueued,identity,wide,cr_mode;
    unsigned slot,source_bytes,source_id,restart,ready_bytes,ready_sum,seal;
    unsigned ticket_version,sequence,recipe,source_sample,raw_bytes,raw_id,raw_sample;
    char path[32];
};
struct image {
    char path[64];
    unsigned size,open,pos;
    int exists;
    unsigned char data[4096],mid[512],tail[512];
};
static struct image fs[512];
static unsigned count,now,wrong_card,stopping,no_mem,short_io,late_io,removes;
static unsigned cut_seek,seek_fail;
static unsigned cut_open,cut_create,cut_remove,cancel_stat;
static unsigned alloc_count,fail_on_alloc;
static struct lab_request jobs[LAB_QSIZE];
static struct card_info card={"B"};
static unsigned studio_lab_auto,studio_lab_raw,lab_tail,lab_head,lab_cancel,lab_running;
static struct image *find(const char *path)
{
    for (unsigned i=0;i<count;i++) if (!strcmp(fs[i].path,path)) return &fs[i];
    CHECK(count<sizeof(fs)/sizeof(fs[0]) && strlen(path)<64);
    struct image *item=&fs[count++];
    strcpy(item->path,path);
    return item;
}
static struct image *image(const char *path,unsigned size,unsigned char id)
{
    struct image *item=find(path);
    CHECK(!item->open);
    item->size=size;
    item->exists=1;
    memset(item->data,id,sizeof(item->data));
    memset(item->mid,id,sizeof(item->mid));
    memset(item->tail,id,sizeof(item->tail));
    item->data[0]=255;
    item->data[1]=216;
    return item;
}
static int lab_exists(const char *path) { return find(path)->exists; }
static int lab_sized(const char *path,unsigned n)
{
    if (cancel_stat && !strcmp(path,JPG))
    {
        /* A menu callback can fire during the blocking FAT stat, before
         * q_restore has finished constructing the request. */
        ++lab_cancel;
        lab_head=lab_tail;
        cancel_stat=0;
    }
    return lab_exists(path) && find(path)->size==n;
}
static int FIO_GetFileSize(const char *path,uint32_t *n)
{
    *n=find(path)->size;
    return !lab_exists(path);
}
static struct image *FIO_OpenFile(const char *path,int flags)
{
    struct image *item=find(path);
    CHECK(flags==(O_RDONLY|O_SYNC) && !item->open);
    if (!item->exists) return NULL;
    if (cut_open) stopping=1;
    item->open=1;item->pos=0;
    return item;
}
static int ticket(const char *path)
{
    return !strncmp(path,"ML/FILM/Q",9) && strlen(path)==20 &&
           (!strcmp(path+16,".PND") || !strcmp(path+16,".JOK"));
}
static struct image *FIO_CreateFile(const char *path)
{
    CHECK(!lab_exists(path) && ticket(path));
    struct image *item=image(path,0,0);
    if (cut_create) stopping=1;
    item->open=2;
    return item;
}
static unsigned FIO_SeekSkipFile(struct image *f,unsigned off,int whence)
{
    CHECK(f->open==1 && off<f->size && whence==SEEK_SET);
    if (stopping) ++late_io;
    if (cut_seek) stopping=1;
    if (seek_fail) return ~0u;
    return f->pos=off;
}
static int FIO_ReadFile(struct image *item,unsigned char *buf,unsigned n)
{
    CHECK(item->open==1 && n<=sizeof(item->data) && n<=item->size);
    if (stopping) ++late_io;
    if (short_io==1) n--;
    if (!item->pos) memcpy(buf,item->data,n);
    else if (item->pos==((item->size/2)&~511u)) {CHECK(n==512);memcpy(buf,item->mid,n);}
    else {CHECK(item->pos==item->size-512 && n==512);memcpy(buf,item->tail,n);}
    item->pos+=n;
    return (int)n;
}
static int FIO_WriteFile(struct image *item,unsigned char *buf,unsigned n)
{
    CHECK(item->open==2 && n<=sizeof(item->data));
    if (stopping) ++late_io;
    if (short_io==2) n--;
    memcpy(item->data,buf,n);
    item->size=n;
    return (int)n;
}
static void FIO_CloseFile(struct image *item)
{
    CHECK(item->open); item->open=0;
}
static void FIO_RemoveFile(const char *path)
{
    struct image *item=find(path);
    CHECK(!item->open && item->exists && ticket(path) && !stopping);
    item->exists=0;
    ++removes;
    if (cut_remove) stopping=1;
}
static int lab_stopping(void) {return stopping;}
static struct card_info *get_ml_card(void) {return &card;}
static struct card_info *get_shooting_card(void) {return wrong_card?NULL:&card;}
static int rt_can_develop(int commit) {CHECK(commit);return !stopping;}
static unsigned get_ms_clock(void) {return now;}
static void lab_enqueue(struct lab_request *j)
{
    CHECK(lab_tail<LAB_QSIZE && j->token==lab_cancel && !stopping && !wrong_card);
    jobs[lab_tail++]=*j;
}
static unsigned lab_sum(unsigned sum,const unsigned char *p,unsigned n)
{
    while (n--) sum=(sum^*p++)*16777619u;
    return sum;
}
static void *studio_rt_alloc(int role,unsigned size,int flags)
{
    CHECK(role==ST_RT_LAB && size==4096 && flags==(MEM_DMA|MEM_LAB_PIN));
    ++alloc_count;
    return no_mem || alloc_count==fail_on_alloc?NULL:malloc(size);
}

static volatile unsigned q_review,q_skipped;
static unsigned irq;
static unsigned cli(void){ CHECK(!irq);return ++irq; }
static void sei(unsigned flags){ CHECK(irq && irq==flags);--irq; }
static int lab_vacant(const char *name){return !stopping && !wrong_card && !lab_exists(name);}
static struct image *lab_create_new(const char *name)
{
    return lab_vacant(name)?FIO_CreateFile(name):NULL;
}
#include "color.h"
#define FILE struct image
static struct lab_request *lab_queue=jobs;
static unsigned studio_lab_state;
#include "job_request.h"
#define lab_lut_sum(p) lab_sum(2166136261u,p,FILM_BIN_SIZE)
#include "pending.inc"
#include "job_control.inc"
#undef FILE
#define COUNT(a) (sizeof(a)/sizeof((a)[0]))
#define MIN(a,b) ((a)<(b)?(a):(b))
static unsigned lab_paused,job_user_pause,cr_progress,studio_lab_progress,lab_error;
static struct {
    unsigned pause_reason,start,raw,outcome,dec,grade,enc,cr_phase[4],pair_order;
    int tries,small,region,reopens;
    unsigned jpg_work;
    unsigned pressure_ms,fail_stage,fail_small,fail_max,wait;
} lab_diag;
enum { CR_SAVED=1,CR_MEMORY=5,CR_SPACE=6,CR_IO=7,CR_CHANGED=9 };
#include "recent.inc"

static void closed(void)
{
    for (unsigned i=0;i<count;i++) CHECK(!fs[i].open);
    CHECK(!irq && !late_io);
}
static void boot(void)
{
    closed();
    lab_head=lab_tail=lab_cancel=lab_running=0;
    studio_lab_raw=studio_lab_auto=1;
    stopping=wrong_card=no_mem=short_io=late_io=removes=0;
    cut_open=cut_create=cut_remove=cancel_stat=0;
    alloc_count=fail_on_alloc=0;
    memset(jobs,0,sizeof(jobs));
    job_request=(struct job_command){0};job_answer=job_answer_at=studio_lab_state=0;
    q_sequence=q_review=cut_seek=seek_fail=0;
    memset(q_states,0,sizeof(q_states));
    q_cancelled=q_cursor=q_scan=q_skipped=q_retry=0;
    memset(q_issued,0,sizeof(q_issued));
    memset(q_generation,0,sizeof(q_generation));
    now=7200;
}
static void setup(void)
{
    boot();
    memset(fs,0,sizeof(fs));
    count=0;
    image(JPG,8000000,1);
    image(RAW,22000000,2);
}
static struct lab_request shot(const char *path)
{
    struct lab_request j={.id=3,.cr_mode=1,.token=lab_cancel};
    CHECK(strlen(path)==29);
    strcpy(j.path,path);
    q_capture(&j);
    return j;
}
static struct lab_request prepare(void)
{
    setup();
    struct lab_request j=shot(JPG);
    CHECK(j.slot==1 && j.source_id && j.source_bytes==8000000);
    CHECK(lab_exists(PND) && !lab_exists(JOK));
    return j;
}
static void drain(void)
{
    for (int i=0;i<24;i++) q_poll();
    closed();
}
static void publish(void)
{
    struct lab_request j=prepare();
    CHECK(q_receipt(&j,8100000,12345));
    CHECK(q_receipt(&j,8100000,12345));
    CHECK(!q_receipt(&j,8100000,12346));
    CHECK(!q_receipt(&j,8100001,12345));
    image(BAK,8000000,1);
    image(JPG,8100000,3);
    boot();
}

static void outcomes(void)
{
    prepare();
    drain(); CHECK(!lab_tail); /* Already issued this boot. */
    boot(); now=5999; drain(); CHECK(!lab_tail);
    now=6100; drain(); drain();
    CHECK(lab_tail==1 && jobs[0].restart && jobs[0].cr_mode==1 && !jobs[0].ready_bytes);
    q_retire(&jobs[0]); CHECK(!lab_exists(PND) && !lab_exists(JOK));
    publish(); drain();
    CHECK(lab_tail==1 && jobs[0].slot==1 && jobs[0].restart &&
          jobs[0].ready_bytes==8100000 && jobs[0].ready_sum==12345);
    q_retire(&jobs[0]); CHECK(!lab_exists(PND) && !lab_exists(JOK) && removes==2);
    publish(); image(BRAW,22000000,2); drain();
    CHECK(lab_tail==1 && jobs[0].restart==4 && jobs[0].ready_bytes==8100000);
    CHECK(lab_exists(PND) && lab_exists(JOK)); /* Retire only after full verification. */
    publish(); studio_lab_raw=0; drain();
    CHECK(!lab_tail && lab_exists(PND) && lab_exists(JOK));
    prepare(); boot(); studio_lab_auto=0; drain();
    CHECK(!lab_tail && lab_exists(PND)); studio_lab_auto=1; drain(); CHECK(lab_tail==1);
    prepare(); boot(); wrong_card=1; drain(); CHECK(!lab_tail && !removes);
    wrong_card=0; drain(); CHECK(lab_tail==1);
    prepare(); boot(); lab_tail=LAB_QSIZE; drain(); CHECK(lab_tail==LAB_QSIZE && !removes);
    lab_tail=0; drain(); CHECK(lab_tail==1);
    prepare(); boot(); no_mem=1; drain(); CHECK(!lab_tail && !removes && lab_exists(PND));
    no_mem=0; drain(); CHECK(lab_tail==1);
    prepare(); boot(); no_mem=1; lab_cancel=1; drain();
    CHECK(!lab_tail && !removes && lab_exists(PND));
    no_mem=0; drain(); CHECK(!lab_tail && removes==1 && !lab_exists(PND));
    puts("PASS restart before and after publication, completed jobs, no duplicate queue, card, options and backlog");
}
static void conflicts(void)
{
    /* Never rebuild missing DCIM entries, remove original media, or mix pairs. */
    for (int mode=0;mode<12;mode++)
    {
        if (mode<5) {prepare();boot();} else publish();
        switch (mode) {
        case 0: find(JPG)->exists=0;break;
        case 1: find(JPG)->size--;break;
        case 2: find(JPG)->data[20]^=1;break;
        case 3: find(PND)->data[32]^=1;break;
        case 4: find(PND)->size--;break;
        case 5: find(JPG)->exists=0;break;
        case 6: find(RAW)->exists=0;break;
        case 7: find(RAW)->data[35]^=1;break;
        case 8: find(JOK)->data[16]^=1;break;
        case 9: find(JOK)->exists=0;break;
        case 10: find(BAK)->data[33]^=1;break;
        case 11: find(JPG)->size--;break;
        }
        drain();
        CHECK(!lab_tail && !removes && lab_exists(PND));
        if (mode==0 || mode==5) CHECK(!lab_exists(JPG));
        if (mode==6) CHECK(!lab_exists(RAW));
    }
    prepare(); boot(); find(RAW)->exists=0; drain();
    CHECK(!lab_tail && q_review==1 && !lab_exists(RAW));
    setup(); no_mem=1; CHECK(!shot(JPG).slot && !lab_exists(PND));
    setup(); short_io=1; CHECK(!shot(JPG).slot && !lab_exists(PND));
    setup(); short_io=2; CHECK(!shot(JPG).slot && lab_exists(PND));
    boot(); drain(); CHECK(!lab_tail && !removes);
    setup(); for (unsigned i=1;i<=Q_SLOTS;i++)
    {
        char path[32]; q_name(path,i,i%2); image(path,8,9);
    }
    CHECK(!shot(JPG).slot && !removes && q_skipped==1);
    CHECK(!q_safe_path("B:/DCIM/100CANON/IMG_0000.JPG"));
    CHECK(!q_safe_path("B:/DCIM/100CANON/IM../001.JPG"));
    CHECK(!q_safe_path("A:/DCIM/100CANON/IMG_0001.JPG"));
    CHECK(!q_safe_path("B:/DCIM/100CANON/IMG_0001.CR2"));
    puts("PASS damaged tickets, missing or changed images, card full, allocation and short I/O failures");
}
static void queue_limits(void)
{
    /* Fill all ticket slots across the two 32-bit maps. Simulate an
     * interrupted run in which none of those records has been retired. */
    setup();
    for (unsigned i=1;i<=Q_SLOTS;i++)
    {
        char path[32];
        snprintf(path,sizeof(path),"B:/DCIM/100CANON/IMG_%04u.CR2",4000+i);
        image(path,20000000+i,(unsigned char)i);
        memcpy(path+25,".JPG",5);
        image(path,8000000+i,(unsigned char)i);
        CHECK(shot(path).slot==i);
    }
    CHECK(q_issued[0]==~0u && q_issued[1]==~0u);
    drain(); CHECK(!lab_tail && !removes);
    boot();
    for (unsigned batch=0;batch<2;batch++)
    {
        drain();
        CHECK(lab_tail==LAB_QSIZE && q_scan==(batch+1)*LAB_QSIZE);
        for (unsigned i=0;i<LAB_QSIZE;i++)
        {
            unsigned slot=batch*LAB_QSIZE+i+1;
            CHECK(jobs[i].slot==slot && jobs[i].source_bytes==8000000+slot);
            CHECK(jobs[i].restart && jobs[i].cr_mode==1);
            q_retire(&jobs[i]);
        }
        lab_tail=lab_head=0;
    }
    drain(); CHECK(!lab_tail && removes==Q_SLOTS);
    puts("PASS 64 pending records, two full batches, high bits, no omission or double issue");
}
static void cancel_edges(void)
{
    /* Cancel during the menu. A new shot can arrive during quick review
     * before the watcher's deferred sweep becomes eligible. */
    prepare();
    lab_cancel=1;
    image(NEXT,7999999,3);
    struct lab_request next=shot(NEXT);
    CHECK(next.slot==2);
    lab_running=1;
    q_poll();
    CHECK(!removes && lab_exists(PND));
    lab_running=0;
    drain();
    CHECK(!lab_exists(PND) && removes==1);
    CHECK(q_receipt(&next,8300000,6767));
    q_retire(&next);
    prepare(); lab_cancel=1; cut_remove=1;
    image(NEXT,7999999,3);
    struct lab_request second=shot(NEXT);
    CHECK(second.slot==2);
    ++lab_cancel;
    q_poll();
    CHECK(stopping && removes==1);
    stopping=cut_remove=0;
    drain(); CHECK(removes==2);
    prepare(); boot();
    lab_tail=1; /* A job accepted before this four-entry restore scan. */
    cancel_stat=1;
    q_poll();
    CHECK(lab_cancel==1 && lab_tail==lab_head);
    drain();
    CHECK(removes==1 && !lab_exists(PND));
    prepare(); boot(); lab_cancel=1; fail_on_alloc=2;
    drain();
    CHECK(!lab_tail && removes==1 && !lab_exists(PND));
    puts("PASS deferred cancellation, active worker, new shot, interrupted sweep and another cancellation");
}
static void power_edges(void)
{
    setup(); cut_seek=1;
    CHECK(!shot(JPG).slot && stopping); closed();
    setup(); cut_open=1;
    CHECK(!shot(JPG).slot && stopping); closed();
    setup(); cut_create=1;
    CHECK(!shot(JPG).slot && stopping); closed();
    prepare(); boot(); cut_open=1; q_poll();
    CHECK(!lab_tail && stopping); closed();
    puts("PASS shutdown between open/create and first I/O");
}
/* Generate true V1 records, including their shorter checksum boundary,
 * independent of the production guard. */
static void legacy(const char *path)
{
    struct image *file=find(path);
    CHECK(file->exists && file->size==100);
    uint32_t old=1;
    memcpy(file->data+4,&old,4);
    uint32_t hash=lab_sum(2166136261u,file->data,76);
    memcpy(file->data+76,&hash,4);
    file->size=80;
}
static void rebind(const char *path,unsigned pos)
{
    struct image *file=find(path);
    CHECK(file->exists && file->size==100 && pos<96);
    file->data[pos]^=1;
    uint32_t hash=lab_sum(2166136261u,file->data,96);
    memcpy(file->data+96,&hash,4);
}
/* Build an older wire image in the memory card fixture only. Do not use
 * q_hash/q_create here: the offsets and seal boundary are the old ABI. */
static void prior_codec(const char *path,uint32_t engine)
{
    struct image *file=find(path);
    CHECK(file->exists && file->size==100);
    memcpy(file->data+84,&engine,4);
    uint32_t seal=lab_sum(2166136261u,file->data,96);
    memcpy(file->data+96,&seal,4);
}
static void upgrades(void)
{
    const uint32_t earlier[]={1792521986u,167409924u,2045166842u,3415231599u};
    for (unsigned i=0;i<COUNT(earlier);++i)
    {
        struct lab_request first=prepare();
        uint32_t engine;
        memcpy(&engine,find(PND)->data+84,4);
        CHECK(engine==LAB_CODEC_HASH);
        prior_codec(PND,earlier[i]);
        unsigned char saved[100];
        memcpy(saved,find(PND)->data,sizeof(saved));
        boot();drain();drain();
        CHECK(lab_tail==1 && !q_review && !removes);
        struct lab_request *j=&jobs[0];
        CHECK(j->restart==1 && j->ticket_version==2 && !j->ready_bytes);
        CHECK(j->sequence==first.sequence && j->recipe==first.recipe);
        CHECK(q_source_ok(j,0) && q_source_ok(j,1));
        CHECK(q_receipt(j,8100000,12345) && q_receipt(j,8100000,12345));
        CHECK(!memcmp(saved,find(PND)->data,sizeof(saved)));
        CHECK(find(JOK)->size==100 && !memcmp(saved+76,find(JOK)->data+76,20));
        /* A second interruption after JPEG publication must leave only
         * the paired RAW preview to do, with the original engine binding. */
        image(BAK,8000000,1);image(JPG,8100000,3);
        boot();drain();drain();
        CHECK(lab_tail==1 && !q_review && !removes);
        CHECK(jobs[0].ready_bytes==8100000 && jobs[0].ready_sum==12345);
        CHECK(!memcmp(saved,find(PND)->data,sizeof(saved)));
        q_retire(&jobs[0]);
        CHECK(removes==2 && !lab_exists(PND) && !lab_exists(JOK));
        /* Valid legacy seals alone must not permit a mixed-generation pair. */
        for (unsigned side=0;side<2;++side)
        {
            publish();
            prior_codec(side?JOK:PND,earlier[i]);drain();
            CHECK(!lab_tail && q_review==1 && !removes && lab_exists(PND) && lab_exists(JOK));
        }
    }
    puts("PASS S23 through S27 V2 to S28, original engine and seal preserved, mixed pairs blocked");
}
static void v2(void)
{
    CHECK(sizeof(struct q_entry)==100);
    struct lab_request j=prepare();
    CHECK(j.ticket_version==2 && j.sequence && j.recipe==111439903u);
    CHECK(q_source_ok(&j,0) && q_source_ok(&j,1));
    find(JPG)->mid[23]^=1;
    CHECK(!q_source_ok(&j,0) && q_source_ok(&j,1));
    find(JPG)->mid[23]^=1;
    find(RAW)->tail[10]^=1;
    CHECK(q_source_ok(&j,0) && !q_source_ok(&j,1));
    for (unsigned i=0;i<10;i++)
    {
        prepare();boot();
        if (i==0) find(JPG)->mid[99]^=1;
        if (i==1) find(JPG)->tail[0]^=1;
        if (i==2) find(RAW)->mid[255]^=1;
        if (i==3) find(RAW)->tail[511]^=1;
        if (i==4) rebind(PND,80);  /* LUT changed, intact seal */
        if (i==5) rebind(PND,84);  /* codec changed, intact seal */
        if (i==6) rebind(PND,4);
        if (i==7) seek_fail=1;
        if (i==8) find(PND)->size=80;
        if (i==9) find(PND)->size=101;
        drain();
        CHECK(!lab_tail && !removes && q_review==1 && lab_exists(PND));
    }
    unsigned offsets[]={12,16,28,32,76,80,84,88,92};
    for (unsigned i=0;i<sizeof(offsets)/sizeof(offsets[0]);i++)
    {
        publish();
        rebind(JOK,offsets[i]); /* re-sealed but bound to different capture */
        drain();
        CHECK(!lab_tail && !removes && q_review==1 && lab_exists(PND) && lab_exists(JOK));
    }
    j=prepare();
    CHECK(q_receipt(&j,8100000,12345));
    boot();drain();
    CHECK(lab_tail==1 && jobs[0].restart==1 && !jobs[0].ready_bytes);
    CHECK(q_receipt(&jobs[0],8100000,12345));
    CHECK(!q_receipt(&jobs[0],8100000,12344));
    setup();no_mem=1;
    j=shot(JPG);
    CHECK(!j.slot && !q_receipt(&j,8100000,12345) && !q_source_ok(&j,0));
    j.manual=1;
    CHECK(q_receipt(&j,8100000,12345) && q_source_ok(&j,0) && !q_source_ok(&j,1));
    setup();find(RAW)->exists=0;
    j=shot(JPG);CHECK(j.slot && j.cr_mode==2 && !j.raw_id && !j.raw_sample);
    image(RAW,22000000,2);CHECK(!q_source_ok(&j,1));
    puts("PASS V2 head/mid/tail, receipt binding, LUT/engine, short reads, untracked and late RAW");
}
static void v1(void)
{
    prepare();legacy(PND);boot();drain();
    CHECK(lab_tail==1 && jobs[0].ticket_version==1 && jobs[0].recipe==q_recipe(3));
    CHECK(!jobs[0].sequence && q_source_ok(&jobs[0],0) && q_source_ok(&jobs[0],1));
    CHECK(q_receipt(&jobs[0],8100000,12345));
    CHECK(find(JOK)->size==80 && find(PND)->size==80);
    q_retire(&jobs[0]);CHECK(removes==2);
    publish();legacy(PND);legacy(JOK);drain();
    CHECK(lab_tail==1 && jobs[0].ticket_version==1 && jobs[0].ready_bytes==8100000);
    q_retire(&jobs[0]);CHECK(removes==2);
    publish();legacy(JOK);drain();CHECK(!lab_tail && !removes && q_review==1);
    publish();legacy(PND);legacy(JOK);find(RAW)->exists=0;drain();
    CHECK(!lab_tail && !removes && q_review==1);
    puts("PASS V1 PND and JOK read, receipt write, retirement, mixed versions and absent RAW");
}
static void gaps(void)
{
    for (unsigned i=0;i<4;i++)
    {
        publish();image(BRAW,22000000,2);
        if (i==0) find(RAW)->exists=0;
        if (i==1) find(JPG)->exists=0;
        if (i==2) find(BRAW)->tail[256]^=1;
        if (i==3) find(BAK)->mid[200]^=1;
        drain();drain();
        CHECK(!lab_tail && !removes && q_review==1 && lab_exists(PND) && lab_exists(JOK));
        CHECK(lab_exists(BRAW) && lab_exists(BAK));
        CHECK(i || !lab_exists(RAW));
        lab_cancel=1;drain();CHECK(!removes && q_review==1);
    }
    setup();find(RAW)->exists=0;
    struct lab_request j=shot(JPG);CHECK(j.cr_mode==2 && q_receipt(&j,8100000,12345));
    image(BAK,8000000,1);image(JPG,8100000,3);boot();drain();
    CHECK(lab_tail==1 && jobs[0].restart==3 && jobs[0].ready_bytes==8100000 && !removes);
    puts("PASS both rename gaps, backup mutation, no resurrection, JPEG-only read-only check");
}
static void deferred(void)
{
    publish();drain();
    CHECK(lab_tail==1 && jobs[0].ready_bytes==8100000);
    lab_head=1;
    CHECK(q_defer(&jobs[0]) && !q_defer(&jobs[0]));
    now+=1999;q_poll();CHECK(lab_tail==1);
    ++now;no_mem=1;q_poll();CHECK(lab_tail==1);
    no_mem=0;now+=500;drain();
    CHECK(lab_tail==2 && jobs[1].ready_bytes==8100000 && jobs[1].ready_sum==12345);
    lab_head=2;CHECK(q_defer(&jobs[1]));
    now+=7999;q_poll();CHECK(lab_tail==2);
    ++now;drain();CHECK(lab_tail==3 && jobs[2].ready_bytes==8100000 && !q_defer(&jobs[2]));
    q_mark_review(1);q_mark_review(1);
    CHECK(q_review==1 && lab_exists(JOK) && lab_exists(PND));
    publish();drain();lab_head=1;now=~0u-750u;
    CHECK(q_defer(&jobs[0]));now+=2001;q_poll();
    CHECK(lab_tail==2 && jobs[1].ready_bytes==8100000);
    publish();drain();lab_head=1;CHECK(q_defer(&jobs[0]));
    find(JPG)->exists=0;now+=2001;drain();
    CHECK(lab_tail==1 && q_review==1 && !lab_exists(JPG));
    publish();drain();lab_head=1;CHECK(q_defer(&jobs[0]));
    find(BAK)->exists=0;image(JPG,8000000,1);now+=2001;drain();
    CHECK(lab_tail==1 && q_review==1 && lab_exists(PND) && lab_exists(JOK));
    publish();drain();lab_head=1;CHECK(q_defer(&jobs[0]));
    find(PND)->exists=0;now+=2001;drain();
    CHECK(lab_tail==1 && q_review==1 && lab_exists(JOK));
    publish();image(BRAW,22000000,2);find(RAW)->exists=0;
    lab_cancel=1;drain();CHECK(!lab_tail && !removes && q_review==1);
    publish();drain();lab_head=1;CHECK(q_defer(&jobs[0]));
    lab_cancel++;drain();now+=5000;drain();CHECK(lab_tail==1 && removes==2);
    puts("PASS delayed RAW-only retries, 2-attempt ceiling, clock wrap, cancellation, deletion, OOM");
}
static void action(unsigned code,unsigned ix,unsigned seal,int expected)
{
    struct job_command cmd={code,ix,seal,lab_cancel};
    CHECK(job_submit(cmd));
    CHECK(!job_submit(cmd));
    job_process_request();
    closed();
    CHECK(!job_request.action && (int)job_answer==expected);
}
static void job_control(void)
{
    struct lab_request a=prepare();
    lab_enqueue(&a);
    action(JOB_REMOVE,0,a.seal^1,4);
    action(JOB_REMOVE,1,a.seal,4);
    CHECK(!removes && !lab_head && lab_exists(PND));
    no_mem=1;action(JOB_REMOVE,0,a.seal,4);no_mem=0;
    wrong_card=1;action(JOB_REMOVE,0,a.seal,4);wrong_card=0;
    ++find(RAW)->mid[5];action(JOB_REMOVE,0,a.seal,4);--find(RAW)->mid[5];
    ++find(JPG)->tail[8];action(JOB_REMOVE,0,a.seal,4);--find(JPG)->tail[8];
    CHECK(!removes && !lab_head);
    action(JOB_REMOVE,0,a.seal,JOB_REMOVE);
    CHECK(removes==1 && lab_head==1 && studio_lab_state==8);
    CHECK(!lab_exists(PND) && lab_exists(JPG) && lab_exists(RAW));
    a=prepare(); lab_enqueue(&a);CHECK(q_receipt(&a,8100000,12345));
    action(JOB_REMOVE,0,a.seal,4);
    CHECK(!removes && !lab_head && lab_exists(PND) && lab_exists(JOK));
    a=prepare(); image(NEXT,7500000,3);
    struct lab_request b=shot(NEXT);
    lab_head=~0u;lab_tail=1;
    jobs[LAB_QSIZE-1]=a;jobs[0]=b;
    action(JOB_REMOVE,0,b.seal,JOB_REMOVE);
    CHECK(lab_head==0 && lab_tail==1 && jobs[0].seal==a.seal && lab_exists(PND) && lab_exists(NEXT));
    CHECK(!lab_exists("ML/FILM/Q0000002.PND"));
    action(JOB_REMOVE,0,b.seal,4);
    CHECK(lab_head==0 && lab_tail==1 && lab_exists(PND));
    puts("PASS darkroom cancel: two-step mailbox, wrong source, stale slot, OOM, card, receipt, index wrap");

    a=prepare();q_mark_review(a.slot);
    action(JOB_RETRY_JPG,1,a.seal^1,4);
    action(JOB_RETRY_RAW,1,a.seal,4);
    CHECK(!lab_tail && q_review==1);
    action(JOB_RETRY_JPG,1,a.seal,JOB_RETRY_JPG);
    action(JOB_RETRY_JPG,1,a.seal,4);
    CHECK(lab_tail==1 && !jobs[0].ready_bytes && !q_review && !removes);
    publish();drain();lab_head=1;q_mark_review(1);
    action(JOB_RETRY_JPG,1,jobs[0].seal,4);
    CHECK(lab_tail==1 && q_review==1);
    action(JOB_RETRY_RAW,1,jobs[0].seal,JOB_RETRY_RAW);
    CHECK(lab_tail==2 && jobs[1].ready_bytes && !q_review && !removes);
    CHECK(lab_exists(PND) && lab_exists(JOK) && lab_exists(JPG) && lab_exists(RAW));
    publish();drain();lab_head=1;q_mark_review(1);
    find(BAK)->exists=0;image(JPG,8000000,1);
    action(JOB_RETRY_RAW,1,jobs[0].seal,4);
    CHECK(lab_tail==1 && q_review==1);
    CHECK(job_submit((struct job_command){JOB_RETRY_RAW,1,jobs[0].seal,lab_cancel}));
    ++lab_cancel;job_process_request();CHECK(job_answer==4 && lab_tail==1);
    puts("PASS darkroom retry: identity, review flag, separate JPG/RAW stages and no duplicate publication");
}
static void job_estimates(void)
{
    struct lab_request a=prepare();
    CHECK(studio_lab_eta()==0);
    lab_enqueue(&a);
    CHECK(job_bias(8000000,0)==3 && job_bias(22000000,1)==-1);
    CHECK(job_bias(0,0)==0 && job_bias(0xffffffff,1)==0);
    CHECK(studio_lab_eta()==53+11);
    jobs[0].ready_bytes=8100000;
    CHECK(studio_lab_eta()==11);
    job_current=job_code(&a);studio_lab_progress=50;
    CHECK(studio_lab_eta()==11+27+11);
    cr_progress=50;
    CHECK(studio_lab_eta()==11+6);
    job_user_pause=1; CHECK(studio_lab_eta()==0);
    job_user_pause=0;lab_diag.pause_reason=1;CHECK(studio_lab_eta()==0);
    lab_diag.pause_reason=0;lab_paused=1;CHECK(studio_lab_eta()==0);
    lab_paused=0;cr_progress=0;job_current=0;
    jobs[0].ready_bytes=0;
    lab_diag.outcome=1;lab_diag.raw=CR_SAVED;
    lab_diag.jpg_work=53000;lab_diag.dec=8000000;lab_diag.enc=16000000;lab_diag.grade=10000000;
    lab_diag.cr_phase[1]=6000;lab_diag.cr_phase[2]=5000;
    lab_remember(&a,3);
    CHECK(recent_total==1 && recent_photos[0].number==3140 && !recent_photos[0].retry);
    CHECK(studio_lab_eta()==53+11);
    lab_diag.outcome=3;lab_diag.raw=CR_CHANGED;
    lab_remember(&a,3); CHECK(!recent_photos[1].retry);
    lab_diag.raw=CR_SPACE;
    lab_remember(&a,3); CHECK(recent_photos[2].retry==JOB_RETRY_RAW);
    lab_error=71;lab_remember(&a,7);
    CHECK(recent_photos[3].retry==JOB_RETRY_JPG);
    lab_error=76;lab_remember(&a,7);
    CHECK(!recent_photos[4].retry);
    a.ticket_version=1;lab_remember(&a,6);
    CHECK(!recent_photos[5].retry);
    CHECK(studio_lab_eta()==53+11);
    puts("PASS darkroom estimates: paused, active, queued, paired, RAW only, adaptation and retry filters");
}
static void recipes(void)
{
    unsigned char *bin=malloc(FILM_BIN_SIZE);
    CHECK(bin);
    for(int i=1;i<=10;i++)
    {
        char p[100];snprintf(p,sizeof(p),"firmware/s11/color/pack/%02d.BIN",i);
        FILE *f=fopen(p,"rb");
        CHECK(f && fread(bin,1,FILM_BIN_SIZE,f)==FILM_BIN_SIZE && fgetc(f)==EOF);
        fclose(f);
        struct lab_request j={.id=i,.recipe=q_recipe(i)};
        CHECK(q_lut_ok(&j,bin));
        bin[FILM_BIN_SIZE/2]^=1;
        CHECK(!q_lut_ok(&j,bin));
    }
    free(bin);
    puts("PASS all ten pinned LUTs and corrupt payload rejection");
}
#define LAB_WORK 1
#define ST_EV_RETRY 14
#define ST_EV_RELEASE 10
static unsigned lab_stage,lab_wait,heap,maximum,ticks,mode,base_ms;
static unsigned GetFreeMemForMalloc(void) {return heap;}
static int studio_lab_max_region(void) {return maximum;}
static void studio_rt_trace(unsigned event,unsigned stage,unsigned value)
{CHECK((event==ST_EV_RETRY || event==ST_EV_RELEASE) && stage==63 && value);}
static void lab_status(unsigned state){CHECK(state==1);studio_lab_state=state;}
static int lab_abort(unsigned token){return stopping||wrong_card||token!=lab_cancel;}
static void lab_wait_event(unsigned channel,unsigned period);
static void job_wait(int commit,unsigned token)
{CHECK(commit && !token);lab_wait_event(1,100);}
#include "pressure.inc"
static void lab_wait_event(unsigned channel,unsigned period)
{
    CHECK(channel==1 && period!=0 && ++ticks<200);
    CHECK(lab_wait==1 && studio_lab_state==1 && lab_paused);
    now+=period;unsigned elapsed=now-base_ms;
    CHECK(lab_head==0 && lab_tail==2);
    if (mode==1 && ticks==3) stopping=1;
    if (mode==2 && ticks==3) wrong_card=1;
    if (mode==3 && ticks==3) ++lab_cancel;
    if (mode==4 && ticks==3) studio_lab_auto=0;
    if (mode==5 && elapsed>=3000) find(RAW)->mid[67]^=0x01,mode=100;
    if (mode==6 && elapsed>=3000) find(JPG)->tail[106]^=1,mode=100;
    if (mode==7 && elapsed>=3000) find(PND)->data[88]^=1,mode=100;
    if (mode==8 && elapsed>=3000) image(BAK,8000000,1),mode=100;
    if (mode==9 && elapsed>=3000) find(RAW)->exists=0;
    if (mode==10 && elapsed>=3000) find(JPG)->exists=0;
    if (mode==11 && elapsed>=3000) image(BRAW,22000000,2),mode=100;
    if (mode==12 && elapsed>=3000) image(JOK,100,2),mode=100;
    if (mode==13) no_mem=elapsed<8300;
    if (mode==14) job_user_pause=elapsed<8400;
    if (mode==15 && elapsed>=15000) lab_resume_epoch++;
    if (mode==16 && elapsed>=15000) maximum=140000;
    if (mode==17 && elapsed>=15000) heap=20200;
    if (mode<15 || mode==100) heap=elapsed<3000?16112:elapsed<6000?16384:16385;
    if (elapsed<6000) CHECK(!alloc_count);
}
static void pressure(void)
{
    for(unsigned k=0;k<=17;k++)
    {
        struct lab_request j=prepare();
        alloc_count=0;
        lab_head=0;lab_tail=2;
        memset(&lab_diag,0,sizeof(lab_diag));
        lab_diag.tries=k>=15?4:0;
        lab_stage=63;lab_diag.small=16112;lab_diag.region=109544;
        mode=k;ticks=0;job_user_pause=0;heap=k>=15?18000:16112;maximum=109544;
        base_ms=now=0xfffff100u;
        int result=lab_pressure_wait(&j);
        CHECK(!lab_paused && !lab_wait && !removes && lab_exists(PND));
        CHECK(lab_diag.wait==now-base_ms && lab_diag.wait==lab_diag.pressure_ms);
        CHECK(lab_diag.fail_stage==63 && lab_diag.fail_small==16112 && lab_diag.fail_max==109544);
        CHECK(lab_head==0 && lab_tail==2);
        if (k>=1 && k<=4) CHECK(!result && !alloc_count);
        else if (k>=5 && k<=12) CHECK(result==-1);
        else
        {
            CHECK(result==1 && lab_diag.tries==(k>=15?5:1));
            CHECK(lab_diag.wait>=(k>=15?15000u:k>=13?8300u:6000u));
        }
        closed();
    }
    struct lab_request j=prepare();
    CHECK(q_receipt(&j,1000000,123));
    CHECK(lab_retry_sources(&j)==-1);
    j.restart=1;CHECK(lab_retry_sources(&j)==1);
    find(JOK)->data[80]^=1;CHECK(lab_retry_sources(&j)==-1);
    closed();
    puts("PASS pressure guard, strict 16 KiB, release and resume, ticket and source identities, cancel, rollover");
}
int main(void)
{
    pressure();
    outcomes();
    conflicts();
    queue_limits();
    cancel_edges();
    power_edges();
    v2();
    upgrades();
    v1();
    gaps();
    deferred();
    job_control();
    job_estimates();
    recipes();
    closed();
    return 0;
}
