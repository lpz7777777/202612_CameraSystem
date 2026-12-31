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
extern int studio_jp_snapshot(unsigned *out, unsigned words);
enum { JP_SETUP=1, JP_WAITING, JP_RECORDING, JP_RETURNING, JP_SAVING };
static volatile unsigned phase, trigger_key, save_key, save_serial;
static unsigned jp_view(void)
{
    return ((unsigned)gui_state&255) | ((unsigned)get_gui_mode()&65535)<<8 |
           (is_play_mode()?1u<<24:0) | (gui_menu_shown()?1u<<25:0);
}
static unsigned jp_mode(unsigned view) { return view>>8 & 65535; }
static int jp_idle(unsigned view) { return view==0; } /* 700D only */
static int jp_dest(unsigned mode,unsigned view)
{
    if (view&(1u<<25)) return 0;
    if (mode==4) return jp_idle(view);
    if (jp_mode(view)==1) return 1;
    return mode!=1 && jp_mode(view)==2;
}
static unsigned jp_key(unsigned k)
{
    if (busy && k>0 && k<=38) {
        if (k==MODULE_KEY_PRESS_HALFSHUTTER || k==MODULE_KEY_PRESS_FULLSHUTTER ||
            k==MODULE_KEY_LV) cancel=1;
        if (phase==JP_WAITING && (k==MODULE_KEY_PLAY || k==MODULE_KEY_MENU))
            trigger_key=k;
        /* Callback runs before ML opens the menu. TRASH while reviewing
         * images must never request a save, even if Canon later goes idle. */
        if ((phase==JP_RECORDING || phase==JP_RETURNING) &&
            k==MODULE_KEY_TRASH && jp_idle(jp_view())) save_key=1;
        last_key=k;
        BARRIER();
        key_serial++;
    }
    return 1;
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
/* Only the normal task may query allocator diagnostics. Keep two slots
 * for end-of-window and pre-save snapshots even under repeated key input. */
static int jp_mem(struct jp_buf *p,unsigned point,unsigned now,const unsigned *before)
{
    struct jp_extra *x=&p->extra;
    if (x->mem_n>=JP_MEM || (point==JP_PERIODIC && x->mem_n>=JP_MEM-2)) {
        x->mem_missed++;return 0;
    }
    struct jp_memory *m=&p->memory[x->mem_n];
    m->elapsed=point==JP_PRE ? 0 : now-p->h.start_ms+x->wait_ms;
    m->tick=((volatile struct jp_head *)&p->h)->ticks;
    m->view=jp_view();m->point=point;
    if (before) memcpy(m->values,before,sizeof(m->values));
    else if (studio_jp_snapshot(m->values,12)!=1) { x->mem_missed++;return 0; }
    if (m->values[10]) { x->evidence|=JP_SAW_IO;x->job_busy++; }
    x->mem_n++;
    return 1;
}
static int jp_ml_menu(void)
{
    /* 700D Studio's direct Quick page remains in mode 0. The core
     * revalidates ownership before it can grant snapshot bit zero. */
    int m=get_gui_mode();
    return !abort_requested() && save_key && gui_menu_shown() &&
           (m==0 || m==2) && !is_play_mode() && job_state_ready_to_take_pic();
}
static int jp_quiet(void)
{
    unsigned d[12];
    return jp_ml_menu() && studio_jp_snapshot(d,12)==1 && !d[10] &&
           (d[11]&1) && jp_ml_menu();
}
static int jp_can_save(void)
{
    return phase==JP_SAVING && save_serial==key_serial && jp_quiet() &&
           save_serial==key_serial;
}
/* No I/O at all before the user explicitly re-enters ML. Check the
 * permission again before opening, every block and the readback. A call
 * already handed to DryOS cannot be cancelled; always close that handle. */
static int jp_save(struct jp_buf *p)
{
    char name[48];
    struct jp_head *h=&p->h;
    if (!jp_can_save() || !get_ml_card() || get_free_space_32k(get_ml_card())<16 ||
        !jp_can_save() || !is_dir("ML/LOGS")) return 0;
    unsigned id;
    for (id=0;id<256;id++) {
        if (!jp_can_save()) return 0;
        snprintf(name,sizeof(name),"ML/LOGS/JP%06d.BIN",id);
        uint32_t n;
        if (FIO_GetFileSize(name,&n)==0) continue;
        if (!jp_can_save()) return 0;
        FILE *old=FIO_OpenFile(name,O_RDONLY|O_SYNC);
        if (old) { FIO_CloseFile(old);continue; }
        if (!jp_can_save()) return 0;
        if (FIO_GetFileSize(name,&n)!=0) break;
    }
    if (id>=256) return 0;
    h->size=jp_bytes(p);
    h->sum=jp_sum(p);
    if (!jp_can_save() || !is_dir("ML/LOGS") || !jp_can_save()) return 0;
    FILE *f=studio_create_file(name);
    if (!f) return 0;
    unsigned pos=0;
    while (pos<h->size && jp_can_save()) {
        unsigned n=h->size-pos;
        if (n>8192) n=8192;
        if (FIO_WriteFile(f,((const char *)p)+pos,n)!=(int)n) break;
        pos+=n;
    }
    FIO_CloseFile(f);
    uint32_t length;
    if (!jp_can_save() || pos!=h->size || FIO_GetFileSize(name,&length) ||
        length!=pos || !jp_can_save()) return 0;
    unsigned expected=h->sum;
    f=FIO_OpenFile(name,O_RDONLY|O_SYNC);
    if (!f) return 0;
    unsigned check=0;
    while (check<length && jp_can_save()) {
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
/* Require a fresh shooting-screen baseline: Canon and ML share mode 2
 * during hand-off. The tail of the old ML menu must not start the clock. */
static int jp_arm(void)
{
    unsigned start=get_ms_clock(), stable=0;
    while (!abort_requested() && get_ms_clock()-start<3500u) {
        if (jp_idle(jp_view()) && job_state_ready_to_take_pic()) {
            if (++stable>=5) return 1;
        } else stable=0;
        msleep(20);
    }
    return 0;
}
static int jp_wait(struct jp_buf *p)
{
    unsigned mode=p->h.mode, start=p->h.start_ms;
    phase=JP_WAITING;
    if (mode!=4) NotifyBox(1800, mode==1?"S29.1 WAIT: PLAY":"S29.1 WAIT: MENU / PLAY");
    else NotifyBox(1300,"S29.1 IDLE 30s");
    while (!abort_requested()) {
        unsigned now=get_ms_clock(), view=jp_view(), key=trigger_key;
        if (now-start>=JP_WAIT || gui_menu_shown()) return 0;
        if ((mode==4 && jp_idle(view)) || (mode!=4 &&
             (key==MODULE_KEY_PLAY || (key==MODULE_KEY_MENU && mode!=1) || jp_dest(mode,view)))) {
            p->extra.wait_ms=now-start;
            p->extra.trigger=mode==4?0:key==MODULE_KEY_PLAY?key:
                key==MODULE_KEY_MENU && mode!=1?key:255; /* view-only */
            p->extra.trigger_view=view;
            p->h.start_ms=now;
            phase=JP_RECORDING;
            return 1;
        }
        msleep(20);
    }
    return 0;
}
static void jp_evidence(struct jp_buf *p,unsigned view,unsigned k,unsigned elapsed)
{
    struct jp_extra *x=&p->extra;
    unsigned prior=x->evidence;
    if (view&(1u<<25)) return;
    if (jp_mode(view)==1) x->evidence|=JP_SAW_PLAY;
    if (jp_mode(view)==2) x->evidence|=JP_SAW_MENU;
    if (!(prior&3) && (x->evidence&3)) x->first_view_ms=elapsed;
    if (k==MODULE_KEY_PRESS_SET && !jp_idle(view)) x->evidence|=JP_SAW_SET;
}
static unsigned jp_capture(struct jp_buf *p)
{
    struct jp_head *h=&p->h;
    struct jp_extra *x=&p->extra;
    unsigned view=x->trigger_view, keys=key_serial, mem=0;
    jp_mark(p,h->start_ms,view,x->trigger==255?0:x->trigger);
    jp_evidence(p,view,0,0);
    jp_mem(p,JP_BEGIN,h->start_ms,NULL);
    done=0;
    if (!x->task_sample) {
        if (++seq==0) seq++;
        BARRIER();token=seq;
        int rc=SetHPTimerAfterNow(JP_US,jp_irq,jp_overrun,(void*)seq);
        if (rc&1) { token=0; return JP_TIMER; }
    }
    while (!abort_requested()) {
        msleep(10);
        unsigned now=get_ms_clock(), elapsed=now-h->start_ms, cur=jp_view(), k=key_serial;
        unsigned key=k==keys?0:last_key;
        if (cur!=view || k!=keys) {
            if (cur!=view) x->gui_changes++;
            if (key) x->last_key_ms=elapsed;
            jp_mark(p,now,cur,key);
            if (k-keys>1) h->missed+=k-keys-1;
            view=cur;keys=k;
        }
        jp_evidence(p,cur,key,elapsed);
        if (h->mode!=4 && !(x->evidence&(h->mode==1?JP_SAW_PLAY:3)) && elapsed>=2000)
            return JP_NO_VIEW;
        if (done) return done;
        if (gui_menu_shown()) return JP_MENU;
        if (elapsed>=JP_WINDOW) return JP_TIME;
        if (elapsed-mem>=500) { jp_mem(p,JP_PERIODIC,now,NULL);mem=elapsed; }
        if (x->task_sample) {
            /* Editing profiles use no high-priority timer. Never trigger
             * the codec, ask for a suite, or wait on a DMA channel. */
            unsigned start=GET_DIGIC_TIMER();
            unsigned why=jp_sample(&run,start);
            unsigned cost=(GET_DIGIC_TIMER()-start)&JP_TIMER_MASK;
            if (cost>h->cost_max) h->cost_max=cost;
            h->cost_sum+=cost;
            if (why) return why;
            if (cost>500 || (h->ticks>=64 && h->cost_sum>h->ticks*100)) return JP_SLOW;
        } else if (!((volatile struct jp_head *)h)->ticks && elapsed>=500) return JP_TIMEOUT;
    }
    return 0;
}
static int jp_return(struct jp_buf *p,unsigned end)
{
    unsigned consecutive=0, last=0, informed=0;
    phase=JP_RETURNING;
    while (!abort_requested()) {
        msleep(50);
        unsigned now=get_ms_clock(), id=key_serial;
        if (now-end>=JP_RETURN) return 0;
        if (gui_menu_shown() && !save_key) return 0;
        if (!save_key && !informed && jp_idle(jp_view()) && now-end>=500) {
            NotifyBox(2500,"S29.1 END: TRASH to save");
            informed=1;
        }
        if (!jp_ml_menu() || id!=last) consecutive=0;
        else if (++consecutive>=20) {
            if (jp_quiet() && id==key_serial) {
                p->extra.save_wait_ms=now-end;
                if (!jp_mem(p,JP_READY,now,NULL)) return 0;
                const unsigned *v=p->memory[p->extra.mem_n-1].values;
                if (!(v[11]&1) || v[10]) return 0;
                p->extra.evidence|=JP_SAW_TRASH|JP_QUIET;
                save_serial=id;phase=JP_SAVING;
                return jp_can_save();
            }
            consecutive=0;
        }
        last=id;
    }
    return 0;
}
static void jp_work(void *arg)
{
    unsigned mode=(unsigned)arg, initial[12], end=0;
    struct jp_buf *p=NULL;
    status=2;
    if (!jp_arm()) { status=7;goto out; }
    if (studio_jp_snapshot(initial,12)!=1 || initial[10] || abort_requested()) goto out;
    p=__mem_malloc(sizeof(*p),MEM_LAB_PIN|MEM_DMA,__FILE__,__LINE__);
    if (!p) {status=3;goto out;}
    memset(p,0,sizeof(*p));
    run=(struct jp_run){.p=p};
    if (abort_requested()) goto out;
    struct jp_head *h=&p->h;
    struct jp_extra *x=&p->extra;
    x->task_sample=mode==2 || mode==3;
    x->mem_limit=JP_MEM;x->shot_bytes=sizeof(*p);
    x->first_view_ms=~0u;
    h->tag=JP_TAG;h->version=JP_VERSION;h->mode=mode;
    h->period_us=x->task_sample?JP_EDIT_US:JP_US;
    h->limit=x->task_sample?JP_WINDOW/10:JP_LIMIT;
    h->row_limit=JP_ROWS;h->mark_limit=JP_MARKS;
    h->start_ms=get_ms_clock();
    x->armed_view=jp_view();
    if (!jp_idle(x->armed_view)) { status=7;goto out; }
    jp_mem(p,JP_PRE,h->start_ms,initial);
    jp_mem(p,JP_ARMED,h->start_ms,NULL);
    if (!jp_wait(p)) { status=7;goto out; }
    unsigned why=jp_capture(p);
    token=0;BARRIER();
    if (abort_requested() || !why) goto out;
    if (why==JP_NO_VIEW || (mode!=4 && !(x->evidence&(mode==1?JP_SAW_PLAY:3)))) { status=8;goto out; }
    if (!h->ticks || why==JP_TIMEOUT) { status=4;goto out; }
    end=get_ms_clock();
    h->span_ms=end-h->start_ms;
    h->reason=why;
    jp_mark(p,end,jp_view(),0);
    jp_mem(p,JP_END,end,NULL);
    if (h->rd || h->wr || h->rd2 || h->wr2) x->evidence|=JP_SAW_ACTIVE;
    if (why>JP_MENU || (mode!=4 && !(x->evidence&JP_SAW_ACTIVE)) ||
        (x->task_sample && !(x->evidence&JP_SAW_SET))) x->evidence|=JP_UNCONFIRMED;
    if (why==JP_TIME) x->evidence|=JP_DELAYED;
    if (!jp_return(p,end)) { status=6;goto out; }
    unsigned inconclusive=x->evidence&JP_UNCONFIRMED;
    status=jp_save(p) ? (inconclusive?9:1) : 5;
out:
    token=0;BARRIER();run.p=NULL;
    if (p) __mem_free(p);
    if (cancel) status=10;
    if (!leaving && !ml_shutdown_requested && !get_halfshutter_pressed() &&
        (gui_menu_shown() || jp_idle(jp_view()))) {
        if (status==1) NotifyBox(2200,"JP%06d.BIN saved",last_index);
        else if (status==9) NotifyBox(3000,"JP%06d saved: CHECK",last_index);
        else if (status==7 || status==8) NotifyBox(3000,"S29.1 MISSED: no trace");
        else if (status==6) NotifyBox(2500,"S29.1 No save: return timeout");
        else NotifyBox(2000,"S29.1 No trace (%d)",status);
    }
    phase=0;busy=0;
}
static MENU_SELECT_FUNC(jp_start)
{
    if (busy || leaving || !priv || (unsigned)priv>4) return;
    cancel=0;
    if (abort_requested() || !job_state_ready_to_take_pic()) {status=2;return;}
    trigger_key=save_key=0;phase=JP_SETUP;busy=1;
    gui_stop_menu();
    unsigned rc=task_create("JPWatch",0x1d,0x2000,jp_work,priv);
    if (!rc || (rc&1)) {busy=0;status=3;}
}
static MENU_UPDATE_FUNC(jp_info)
{
    if (busy) MENU_SET_VALUE(phase>=JP_RETURNING?"Saving":"Tracing");
    else if (status==1) MENU_SET_VALUE("JP%06d",last_index);
    else if (status==7 || status==8) MENU_SET_VALUE("MISSED");
    else if (status==9) MENU_SET_VALUE("Check JP%06d",last_index);
    else if (status==10) MENU_SET_VALUE("Cancelled");
    else if (status) MENU_SET_VALUE("Retry %d",status);
    else MENU_SET_VALUE("S29.1");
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
