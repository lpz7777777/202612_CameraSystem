/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host test using actual runtime, signal, memory accounting and trace code. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#define MIN(x,y) ((x)<(y)?(x):(y))
#define MAX(x,y) ((x)>(y)?(x):(y))
#define MEM_LAB 8
#define MEM_DMA 1
#define MEM_LAB_PIN 16
#define SEM_CREATE_LOCKED 0
#define BMPPITCH 960
#define GUIMODE_PLAY 12
#define GUIMODE_ML_MENU 2
#define GUISTATE_MENUDISP 5
static int center;
static int job_center_active(void) {return center;}
#define GUISTATE_IDLE 0
#include "studio_runtime.h"
#include "work_policy.h"
struct semaphore { unsigned given; };
static struct semaphore signals[3];
static unsigned allocations,now,mask,fail_channel;
static unsigned cli(void) { assert(!mask);return mask++; }
static void sei(unsigned flag) { assert(mask && !flag);mask=0; }
static unsigned get_ms_clock(void) { assert(!mask);return now; }
static struct semaphore *create_named_semaphore(const char *name,unsigned mode)
{
    assert(!mask && name && !mode);
    if (fail_channel) return NULL;
    assert(allocations<3);
    return &signals[allocations++];
}
static void give_semaphore(struct semaphore *s) {assert(!mask);++s->given;}
static void take_semaphore(struct semaphore *s,unsigned ms)
{assert(!mask && ms);if(s->given)--s->given;else now+=ms;}
static void msleep(unsigned ms) {assert(!mask && ms);now+=ms;}
#include "events.inc"
static int stop,half,movie,interval,popup,front=1;
static int lv,lv_dispsize=1,menu_shown,studio_menu_opening,studio_preview,studio_menu_returning;
static int CURRENT_GUI_MODE,PLAY_MODE,QR_MODE,LV_PAUSED,RECORDING,EXT_MONITOR_CONNECTED;
static int sensor_cleaning,lab_shooting,gui_state,menu_redraw_cancel,DISPLAY_STATEOBJ=1,DISPLAY_IS_ON=1;
#define PLAY_OR_QR_MODE (PLAY_MODE || QR_MODE)
static struct {int job_state;} lens_info;
int studio_dashboard=1;
static int lab_stopping(void) {return stop;}
static int get_halfshutter_pressed(void) {return half;}
static int is_movie_mode(void) {return movie;}
static int is_intervalometer_running(void) {return interval;}
static int studio_film_lv_active(void) {return 0;}
static int studio_popup_active(void) {return popup;}
static int studio_preview_ready(void) {return 0;}
static void studio_film_before_flip(void) {}
void studio_dashboard_before_flip(void) {}
void studio_trim_graphics(void) {}
static int canon_gui_front_buffer_disabled(void) {return front;}
static _Alignas(1048576) uint8_t lcd[1048576];
static uint8_t *bmp_vram_raw(void) {return lcd+0x100;}
static uint8_t *bmp_vram_real(void) {return lcd+0x100;}
static uint8_t *bmp_vram_idle(void) {return lcd+0x80100;}
static unsigned lab_cancel,q_skipped,rt_used,fail_alloc,last_flags,late;
volatile unsigned studio_rt_live_bytes,studio_rt_spare_bytes,studio_rt_peak,studio_rt_denied;
volatile unsigned studio_paint_repairs,studio_paint_reuses;
static struct {unsigned pause_reason,stall_ms[ST_REASON_COUNT],cr_phase[4],cr_batch,pace_pause,pace_credit,pace_ms,settled,cr_chunk,max_io_us,cr_max_io_us,cr_src_us,cr_dest_us,cr_check_us,cr_pairs,cr_build_src_us,cr_shift_bytes,cr_align,split,jpg_done,lut_parts,pressure_ms,fail_stage,fail_small,fail_max,before_small,during_small,thumb_us,finish_us,pair_order,second_ms,probes,yield_max;} lab_diag;
static void *__mem_malloc(unsigned n,unsigned flags,const char *file,unsigned line)
{
    assert(!mask && file && line);
    last_flags=flags;
    if(late) lv=0;
    return fail_alloc?0:malloc(n);
}
#include "studio_memory.h"
#include "runtime.inc"
static int lab_abort(unsigned token) {return token!=lab_cancel || stop;}
static unsigned file_size,exists;
static int FIO_GetFileSize(const char *p,uint32_t *s)
{assert(!mask && p);*s=file_size;return !exists;}
static int lab_exists(const char *p) {assert(p);return exists;}
#include <fcntl.h>
static int lookup_error,closed;
static FILE *FIO_OpenFile(const char *name,int flags)
{
    assert(name && flags==(O_RDONLY|O_SYNC));
    return lookup_error?stdin:NULL;
}
static void FIO_CloseFile(FILE *f) {assert(f==stdin);closed=1;}
#include "rt_log.inc"
static void check_scheduling(void)
{
    assert(rt_can_develop(1) && studio_rt_owner()==ST_RT_DASH);
    rt_observe();unsigned epoch=studio_rt_epoch;rt_observe();assert(epoch==studio_rt_epoch);
    menu_shown=1;rt_observe();assert(studio_rt_epoch==epoch+1);
    assert(studio_rt_owner()==ST_RT_MENU && rt_can_develop(0) && !rt_can_develop(1));
    popup=1;assert(studio_rt_owner()==ST_RT_POP);popup=0;
    memset(bmp_vram_idle(),0x3a,480*960);
    assert(!studio_rt_menu_copy(studio_rt_epoch,0,NULL));
    assert(!studio_rt_menu_copy(studio_rt_epoch,0,lcd+0x108));
    assert(!studio_rt_menu_copy(studio_rt_epoch,0,bmp_vram_idle()));
    assert(studio_rt_menu_copy(studio_rt_epoch,0,bmp_vram_raw()));
    for(int i=0;i<480;i++) assert(bmp_vram_real()[i*960+719]==0x3a && !bmp_vram_real()[i*960+720]);
    studio_rt_before_flip();assert(!studio_rt_menu_copy(studio_rt_epoch,0,bmp_vram_raw()));
    front=0;assert(!studio_rt_menu_copy(studio_rt_epoch,1,bmp_vram_raw()));front=1;
    menu_shown=0;QR_MODE=1;assert(rt_can_develop(0) && !rt_can_develop(1));
    QR_MODE=0;PLAY_MODE=1;assert(rt_blocked(0)==ST_PLAYBACK);PLAY_MODE=0;
    menu_shown=1;CURRENT_GUI_MODE=GUIMODE_ML_MENU;
    assert(!rt_can_develop(1)); center=1; assert(rt_can_develop(1));
    QR_MODE=1; assert(!rt_can_develop(1));QR_MODE=0;
    half=1; assert(!rt_can_develop(1));half=0;
    gui_state=GUISTATE_MENUDISP;assert(!rt_can_develop(1));gui_state=0;
    center=menu_shown=0;
    CURRENT_GUI_MODE=GUIMODE_PLAY;assert(!rt_can_develop(0));CURRENT_GUI_MODE=0;
    half=1;assert(rt_blocked(0)==ST_SHUTTER);half=0;
    lab_shooting=1;assert(studio_rt_owner()==ST_RT_CANON);lab_shooting=0;
    interval=1;assert(!rt_can_develop(1));interval=0;
    sensor_cleaning=1;assert(!rt_can_develop(0));sensor_cleaning=0;
    lv=1;assert(rt_blocked(0)==ST_VIEWFINDER && studio_rt_owner()==ST_RT_LIVE);
    assert(!studio_rt_alloc(ST_RT_LIVE,32, MEM_DMA|64));
    void *p=studio_rt_alloc(ST_RT_LIVE,1024,MEM_LAB);
    assert(p && last_flags==MEM_LAB_PIN);studio_rt_free(p);
    late=1;assert(!studio_rt_alloc(ST_RT_LIVE,1024,MEM_DMA));late=0;
    assert(!studio_rt_alloc(ST_RT_DASH,768*1024+1,MEM_DMA|MEM_LAB_PIN));
    fail_alloc=1;assert(!studio_rt_alloc(ST_RT_LAB,800,MEM_LAB));fail_alloc=0;
    stop=1;assert(rt_blocked(0)==ST_HALT && !studio_rt_alloc(ST_RT_LAB,4096,0));stop=0;
    rt_used=400;studio_account_memory(2,400,1);rt_used=0;studio_account_memory(2,400,0);
    assert(studio_rt_photo_peak()==400 && !studio_rt_spare_bytes && !studio_rt_block_count());
}
int main(void)
{
    studio_event_signal(ST_CH_WORK);
    fail_channel=1;studio_event_listen(ST_CH_WORK);studio_event_wait(ST_CH_WORK,140);
    assert(now==60 && !allocations);
    fail_channel=0;studio_event_listen(ST_CH_WORK);studio_event_listen(ST_CH_WORK);
    studio_event_listen(ST_CH_FILM_APPLY);studio_event_signal(ST_CH_FILM_APPLY);
    studio_event_wait(ST_CH_FILM_APPLY,100);studio_event_wait(ST_CH_WORK,0);
    assert(now==60 && allocations==2);
    half=1;now=0xfffffff0u;rt_wait_worker(0,0);half=0;
    assert(lab_diag.stall_ms[ST_SHUTTER]==60 && !rt_work_wait);
    check_scheduling();
    rt_next=rt_saved=0xfffffff0u;rt_lost=0;
    for(unsigned i=0;i<82;i++)studio_rt_trace(ST_EV_PARAM_REQ,i,~i);
    assert(rt_next-rt_saved==64 && rt_lost==18);
    char s[1664]={0},name[32];unsigned size;
    rt_unsaved=1;
    unsigned n;
    assert(!st_p95(0,&n) && !n);
    for(int i=0;i<19;i++) studio_latency_record(0,80000);
    studio_latency_record(0,85000);
    assert(st_p95(0,&n)==80 && n==20);
    studio_latency_record(0,80001);
    assert(st_p95(0,&n)==100 && n==21);
    studio_latency_record(1,1000001);
    assert(st_p95(1,&n)==1001 && n==1);
    assert(rt_describe(s,sizeof(s))==rt_next);
    assert(strstr(s,"lost=18 trim=48") && strstr(s,".3.51.ffffffae,") && !mask);
    assert(strstr(s,"latency=21/100/1/1001 "));
    lookup_error=1;
    assert(rt_log_next(name,&size,0)==-1 && closed);
    lookup_error=0;
    assert(rt_log_next(name,&size,0)==0 && !strcmp(name,"ML/FILM/S28.LOG"));
    exists=1;file_size=234;assert(rt_log_next(name,&size,0)==1);
    file_size=262144;assert(rt_log_next(name,&size,0)==-1);
    assert(!strcmp(name,"ML/FILM/S28G.LOG"));
    puts("PASS task policy, signal loss and wakeup, clock/sequence rollover, memory, LCD, bounded diagnostics");
}
