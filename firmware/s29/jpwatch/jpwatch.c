/* SPDX-License-Identifier: GPL-2.0-or-later
 * Optional 700D/1.1.5-only passive JPEG path study. No hooks into
 * Canon jobs, exposure, the image pipeline or the Studio worker.
 */
#include <module.h>
#include <dryos.h>
#include <property.h>
#include <bmp.h>
#include <menu.h>
#include <shoot.h>
#include <edmac.h>
#include <timer.h>
#include <fio-ml.h>
#include <notify_box.h>
#include <debug.h>
extern volatile int studio_lab_state;
extern FILE *studio_create_file(const char *);
extern int is_play_mode(void);
extern int get_gui_mode(void);
extern int job_state_ready_to_take_pic(void);

/* 700D.115 only. Live state from the ML accessors, routing/dimensions
 * from Canon's shadow, per src/edmac.c. 3 and 5 can BOTH retain 7.
 * Do not scan 120 entries and use the first match. 6 is a copy control. */
static inline unsigned jp_clock(void) { return MEM(0xC0400008) & 2; }
static inline unsigned jp_active(unsigned c) {return edmac_get_state(c);}
static inline unsigned jp_link(unsigned id)
{
    return shamem_read(id==18 ? 0xC0F05204u : id==20 ? 0xC0F0520Cu : 0xC0F05020u+4*id);
}
static inline unsigned jp_dim(unsigned c,unsigned off)
{
    return shamem_read((c==25?0xC0F26900u:c==18?0xC0F26200u:
                        c==13?0xC0F04D00u:0xC0F26400u)+off);
}
#include "record.h"

static struct jp_run run;
static volatile unsigned token, done, leaving, busy, cancel;
static volatile unsigned key_serial, last_key;
static volatile unsigned status, last_index;
static unsigned seq;
#define BARRIER() __asm__ volatile("":::"memory")
static unsigned jp_key(unsigned k)
{
    if (busy && k>0 && k<=38) {
        if (k==MODULE_KEY_PRESS_HALFSHUTTER || k==MODULE_KEY_PRESS_FULLSHUTTER ||
            k==MODULE_KEY_LV) cancel=1;
        last_key=k;
        BARRIER();
        key_serial++;
    }
    return 1; /* never swallow or inject input */
}
static int abort_requested(void)
{
    return leaving || ml_shutdown_requested || cancel || lv || sensor_cleaning ||
           get_halfshutter_pressed() || is_movie_mode() ||
           studio_lab_state==1 || studio_lab_state==2;
}
/* Single-core DryOS. A late interrupt cannot use a freed buffer or a later
 * run: validate the generation before dereferencing anything. No allocation,
 * UI, file I/O, waits, or re-entry into the Canon JPEG engine from IRQ. */
static void jp_overrun(int expiry, void *arg);
static void jp_irq(int expiry, void *arg)
{
    unsigned start=GET_DIGIC_TIMER();
    unsigned id=(unsigned)arg;
    if (!id || token!=id || leaving || cancel || ml_shutdown_requested) return;
    BARRIER();
    struct jp_head *h=&run.p->h;
    unsigned end=jp_sample(&run,start);
    unsigned used=(GET_DIGIC_TIMER()-start)&JP_TIMER_MASK;
    if (used>h->cost_max) h->cost_max=used;
    h->cost_sum+=used;
    if (used>500 || (h->ticks>=64 && h->cost_sum>h->ticks*100)) end=JP_SLOW;
    if (!end) {
        /* Relative to NOW, never issue an immediate catch-up storm. */
        int rc=SetHPTimerAfterNow(JP_US,jp_irq,jp_overrun,arg);
        if (!(rc&1)) return;
        h->err=rc;end=JP_TIMER;
    }
    BARRIER();done=end;
}
static void jp_overrun(int expiry, void *arg)
{
    if (!token || token!=(unsigned)arg || leaving || cancel || ml_shutdown_requested) return;
    BARRIER();
    if (++run.p->h.overrun>=8) { done=JP_SLOW;return; }
    jp_irq(expiry,arg);
}
static unsigned jp_view(void)
{
    return ((unsigned)gui_state&255) | ((unsigned)get_gui_mode()&65535)<<8 |
           (is_play_mode()?1u<<24:0) | (gui_menu_shown()?1u<<25:0);
}
static int jp_save(struct jp_buf *p)
{
    char name[48];
    struct jp_head *h=&p->h;
    if (!get_ml_card() || get_free_space_32k(get_ml_card())<16 || !is_dir("ML/LOGS")) return 0;
    /* A bounded search in a dedicated namespace, never touch an older log. */
    unsigned id;
    for (id=0;id<256;id++) {
        if (abort_requested()) return 0;
        snprintf(name,sizeof(name),"ML/LOGS/JP%06d.BIN",id);
        uint32_t n;
        if (FIO_GetFileSize(name,&n)==0) continue;
        FILE *old=FIO_OpenFile(name,O_RDONLY|O_SYNC);
        if (old) { FIO_CloseFile(old);continue; }
        if (FIO_GetFileSize(name,&n)!=0) break;
    }
    if (id>=256) return 0;
    h->size=jp_bytes(p);
    h->sum=jp_sum(p);
    if (abort_requested() || !job_state_ready_to_take_pic()) return 0;
    if (!is_dir("ML/LOGS") || abort_requested()) return 0;
    FILE *f=studio_create_file(name);
    if (!f) return 0;
    unsigned pos=0;
    while (pos<h->size && !abort_requested()) {
        unsigned n=h->size-pos;
        if (n>8192) n=8192;
        if (FIO_WriteFile(f,((const char *)p)+pos,n)!=(int)n) break;
        pos+=n;
    }
    FIO_CloseFile(f);
    uint32_t length;
    if (abort_requested() || pos!=h->size || FIO_GetFileSize(name,&length) || length!=pos) return 0;
    unsigned expected=h->sum;
    f=FIO_OpenFile(name,O_RDONLY|O_SYNC);
    if (!f) return 0;
    unsigned check=0;
    while (check<length && !abort_requested()) {
        unsigned n=length-check;
        if (n>8192) n=8192;
        if (FIO_ReadFile(f,((char *)p)+check,n)!=(int)n) break;
        check+=n;
    }
    FIO_CloseFile(f);
    if (check!=length || h->n>JP_ROWS || jp_bytes(p)!=length ||
        h->size!=length || h->sum!=expected || jp_sum(p)!=expected) return 0;
    last_index=id;
    return 1;
}
static void jp_work(void *arg)
{
    unsigned mode=(unsigned)arg;
    struct jp_buf *p=NULL;
    status=2;
    for (int i=0;i<70 && gui_menu_shown() && !abort_requested();i++) msleep(20);
    if (gui_menu_shown() || abort_requested() || !job_state_ready_to_take_pic()) goto out;
    p=__mem_malloc(sizeof(*p),MEM_LAB_PIN|MEM_DMA,__FILE__,__LINE__);
    if (!p) {status=3;goto out;}
    memset(p,0,sizeof(*p));
    run=(struct jp_run){.p=p};
    if (abort_requested()) goto out;
    NotifyBox(1100,"S29  Trace 30s   /   PLAY");
    struct jp_head *h=&p->h;
    h->tag=JP_TAG;h->version=JP_VERSION;h->mode=mode;
    h->period_us=JP_US;h->limit=JP_LIMIT;h->row_limit=JP_ROWS;h->mark_limit=JP_MARKS;
    unsigned view=jp_view(), keys=key_serial;
    h->start_ms=get_ms_clock();
    jp_mark(p,h->start_ms,view,0);
    done=0;
    if (++seq==0) seq++;
    BARRIER();token=seq;
    int rc=SetHPTimerAfterNow(JP_US,jp_irq,jp_overrun,(void*)seq);
    if (rc&1) {token=0;status=4;goto out;}
    unsigned why=0;
    while (!abort_requested()) {
        msleep(10);
        unsigned now=get_ms_clock(),cur=jp_view(),k=key_serial;
        if (cur!=view || k!=keys) {
            jp_mark(p,now,cur,k!=keys?last_key:0);
            if (k-keys>1) h->missed+=k-keys-1;
            view=cur;keys=k;
        }
        if (done) {why=done;break;}
        if (gui_menu_shown()) {why=JP_MENU;break;}
        if (now-h->start_ms>=30000) {why=JP_TIME;break;}
        if (!((volatile struct jp_head *)h)->ticks && now-h->start_ms>=500) {why=JP_TIMEOUT;break;}
    }
    token=0;BARRIER();
    if (abort_requested() || !why) goto out;
    h->span_ms=(unsigned)get_ms_clock()-h->start_ms;
    h->reason=why;
    jp_mark(p,get_ms_clock(),jp_view(),0);
    /* Let the camera finish any in-flight operation before log I/O. */
    for (int i=0;i<600 && !abort_requested();i++) {
        msleep(50);
        if (i>=9 && job_state_ready_to_take_pic() && !is_play_mode() &&
            (gui_menu_shown() || get_gui_mode()==0)) break;
        if (i==12 || i==210 || i==420) NotifyBox(2000,"S29  Return to Studio to save");
    }
    if (abort_requested()) goto out;
    if (!job_state_ready_to_take_pic() || is_play_mode() || (!gui_menu_shown() && get_gui_mode()!=0)) {status=6;goto out;}
    status=jp_save(p) ? 1 : 5;
out:
    token=0;BARRIER();run.p=NULL;
    if (p) __mem_free(p);
    if (!leaving && !ml_shutdown_requested && !get_halfshutter_pressed()) {
        if (status==1) NotifyBox(2200,"S29  JP%06d.BIN  saved",last_index);
        else NotifyBox(2000,"S29  No trace (%d)",status);
    }
    busy=0;
}
static MENU_SELECT_FUNC(jp_start)
{
    if (busy || leaving || !priv || (unsigned)priv>4) return;
    cancel=0;
    if (abort_requested() || !job_state_ready_to_take_pic()) {status=2;return;}
    busy=1;
    gui_stop_menu();
    unsigned rc=task_create("JPWatch",0x1d,0x2000,jp_work,priv);
    if (!rc || (rc&1)) {busy=0;status=3;}
}
static MENU_UPDATE_FUNC(jp_info)
{
    if (busy) MENU_SET_VALUE("Tracing");
    else if (status==1) MENU_SET_VALUE("JP%06d",last_index);
    else if (status) MENU_SET_VALUE("Retry %d",status);
    else MENU_SET_VALUE("S29");
}
static struct menu_entry menu[]={
    { .name="S29 JPEG trace", .select=menu_open_submenu, .update=jp_info,
      .help="Read-only EDMAC study. Empty the film queue first.",
      .children=(struct menu_entry[]){
          {.name="Playback trace",.select=jp_start,.priv=(void*)1,.help="Open PLAY and step through photos. Return within 30s."},
          {.name="Resize trace",.select=jp_start,.priv=(void*)2,.help="Canon resize. Use a disposable test image."},
          {.name="Creative trace",.select=jp_start,.priv=(void*)3,.help="Canon filter. Use a disposable test image."},
          {.name="Idle control",.select=jp_start,.priv=(void*)4,.help="Leave the camera idle, then return to Studio."},
          MENU_EOL
      } }
};
static unsigned jp_init(void)
{
    if (!is_camera("700D","1.1.5") || edmac_get_dir(25)!=EDMAC_DIR_READ ||
        edmac_get_dir(18)!=EDMAC_DIR_WRITE || edmac_get_base(25)!=0xC0F26900u ||
        edmac_get_base(18)!=0xC0F26200u || edmac_channel_to_index(25)!=7 ||
        edmac_get_dir(13)!=EDMAC_DIR_READ || edmac_get_dir(20)!=EDMAC_DIR_WRITE ||
        edmac_get_base(13)!=0xC0F04D00u || edmac_get_base(20)!=0xC0F26400u ||
        edmac_channel_to_index(13)!=5) return 1;
    menu_add("Debug",menu,COUNT(menu));return 0;
}
static unsigned jp_deinit(void)
{
    leaving=1;token=0;BARRIER();
    menu_remove("Debug",menu,COUNT(menu));return 0;
}
MODULE_INFO_START()
    MODULE_INIT(jp_init)
    MODULE_DEINIT(jp_deinit)
MODULE_INFO_END()
MODULE_CBRS_START()
    MODULE_CBR(CBR_KEYPRESS,jp_key,0)
MODULE_CBRS_END()
