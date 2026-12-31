/* SPDX-License-Identifier: GPL-2.0-or-later
 * Run under WSL with python3 -B firmware/s21/test_pending.py.
 * Simulate card files, camera/UI state changes and a cold boot. All file
 * operations are in memory. Never issue a computer filesystem request. */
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
    unsigned slot,source_bytes,source_id,restart,ready_bytes,ready_sum;
    char path[32];
};
struct image {
    char path[64];
    unsigned size,open;
    int exists;
    unsigned char data[4096];
};
static struct image fs[512];
static unsigned count,now,wrong_card,stopping,no_mem,short_io,late_io,removes;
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
    item->data[0]=255;
    item->data[1]=216;
    return item;
}
static int lab_exists(const char *path) { return find(path)->exists; }
static int lab_sized(const char *path,unsigned n)
{
    if (cancel_stat && !strcmp(path,PND))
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
    item->open=1;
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
static int FIO_ReadFile(struct image *item,unsigned char *buf,unsigned n)
{
    CHECK(item->open==1 && n<=sizeof(item->data) && n<=item->size);
    if (stopping) ++late_io;
    if (short_io==1) n--;
    memcpy(buf,item->data,n);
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

#define FILE struct image
#include "pending.inc"
#undef FILE

static void closed(void)
{
    for (unsigned i=0;i<count;i++) CHECK(!fs[i].open);
    CHECK(!late_io);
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
    CHECK(!lab_tail && !lab_exists(PND) && !lab_exists(JOK));
    publish(); studio_lab_raw=0; drain();
    CHECK(!lab_tail && !lab_exists(PND));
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
    CHECK(lab_tail==1 && jobs[0].cr_mode==2 && !lab_exists(RAW));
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
    setup(); cut_open=1;
    CHECK(!shot(JPG).slot && stopping); closed();
    setup(); cut_create=1;
    CHECK(!shot(JPG).slot && stopping); closed();
    prepare(); boot(); cut_open=1; q_poll();
    CHECK(!lab_tail && stopping); closed();
    puts("PASS shutdown between open/create and first I/O");
}
int main(void)
{
    outcomes();
    conflicts();
    queue_limits();
    cancel_edges();
    power_edges();
    closed();
    return 0;
}
