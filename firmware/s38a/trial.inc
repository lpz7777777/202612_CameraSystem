/* SPDX-License-Identifier: GPL-2.0-or-later
 * 700D.115 only. Single fixed ImagePlay chart. No shutter, filesystem, raw
 * register programming, host-provided payload, custom IRQ or task replacement.
 * Private DMA pages are retained even after success. A reply is not a fence. */
#define J38_INFO 0x81200540u
#define J38_YUV  (J38_INFO+1u)
#define J38_JPG  (J38_INFO+2u)
#if defined(SL_HOST_TEST) && !defined(J38_TEST)
#define j38_used 0
#define j38_read(a,b,c,d) 0
#define j38_start() 3
#else
#ifndef J38_TEST
#include "exmem.h"
#define J38_FN(addr,type) ((type)(uintptr_t)(addr))
#endif
#define J38_PIX 38400u
#define J38_CAP 262144u
#define J38_PAGE 4096u
#define J38_IN (4*J38_PAGE)
#define J38_SIZE (J38_IN+2*J38_PIX+J38_CAP+5*J38_PAGE)
#define J38_PLAY 0x27e4cu
#define J38_T __attribute__((target("thumb"),noinline))
static void __attribute__((noinline)) j38_sleep(unsigned t) { msleep(t); }
static unsigned * __attribute__((noinline)) j38_new(void *a) {return (unsigned*)CreateMemorySuite(a,J38_IN,0);}
#define J38_REF 0x38facu
#define J38_AUX 0x431b4u
typedef void (*j38_life)(void);
#include "../s38/chart.h"
_Static_assert(sizeof(chart38)==1793,"only the original 160x120 chart");
struct j38_reply {
    unsigned magic,seq,phase,fail,small,heap,largest,available;
    unsigned op,init,token,paused,guard,callbacks,length,done;
    unsigned status[2],us[2],delta,head,tail,attempts;
    unsigned before,acquired,released,after,owner,blocker,wait_ms,final;
};
_Static_assert(sizeof(struct j38_reply)==128,"short chart report");
struct j38_evt { volatile unsigned status,us,seen; };
static struct j38_reply j38;
static struct j38_evt j38_e[2];
static volatile unsigned j38_used;
static unsigned char *j38_area;
static unsigned j38_len,j38_epoch;
static unsigned *j38_suite;
typedef void (*j38_notice)(struct j38_evt *,unsigned);
typedef unsigned (*j38_submit)(unsigned,unsigned *,j38_notice,struct j38_evt *);
typedef void (*j38_release)(unsigned);
typedef unsigned (*j38_claim)(void);
static unsigned char *j38_in(void) { return j38_area+J38_PAGE; }
static unsigned char *j38_y(void) { return j38_in()+J38_IN+J38_PAGE; }
static unsigned char *j38_color(void) { return j38_y()+J38_PIX+J38_PAGE; }
static unsigned char *j38_out(void) { return j38_color()+J38_PIX+J38_PAGE; }
static void j38_notify(struct j38_evt *e,unsigned rc)
{
    /* ImagePlay owns its mutex here. Do not dispose, log or resubmit. */
    e->us=(unsigned)get_us_clock();
    e->status=rc;
    D5_FENCE();
    e->seen++;
}
static int J38_T j38_eligible(int held)
{
    j38.op=RAM36(J38_PLAY+8);
    j38.init=RAM36(J38_PLAY+28);
    j38.token=RAM36(J38_PLAY+32);
    j38.paused=RAM36(J38_PLAY+44);
    return !j38.op && j38.init==1 && j38.token==(held==1) &&
        j38.paused==(held<0?65536u:0u) && RAM36(J38_REF)==(held>=0) &&
        RAM36(J38_PLAY+12) && RAM36(J38_PLAY+16) && RAM36(J38_PLAY+20) &&
        RAM36(J38_PLAY+24) && RAM36(J38_PLAY+40) &&
        h34_enabled() && sl_grant(j38_epoch,2) && j38.seq==rs_seq &&
        rs_available() && !sl_busy() && !lab_error && !ml_shutdown_requested &&
        !gui_menu_shown() && !CURRENT_GUI_MODE && !gui_state &&
        !sl_panel_on() && (icu_uilock & 0xffff)==95 && battery_level_bars>=2 &&
        GetFreeMemForMalloc()>=20480 && !job_user_pause;
}
static unsigned J38_T j38_guards(void)
{
    unsigned char *p[]={j38_area,j38_in()+J38_IN,j38_y()+J38_PIX,
            j38_color()+J38_PIX,j38_out()+J38_CAP};
    for(unsigned i=0;i<5;i++)
        for(unsigned k=0;k<J38_PAGE;k++)
            if(p[i][k]!=0xa5) return i+1;
    return 0;
}
static int J38_T j38_job(unsigned i,unsigned *args)
{
    struct j38_evt *e=&j38_e[i];
    if(!j38_eligible(0)) return 10;
    unsigned token=J38_FN(0xff23bb38,j38_claim)();
    if(token!=J38_PLAY+32) return 11;
    unsigned msg=0, start=(unsigned)get_us_clock();
    if(j38_eligible(1)) {
        j38.attempts++;
        msg=J38_FN(i?0xff23b6f0:0xff23b660,j38_submit)(token,args,j38_notify,e);
    }
    J38_FN(0xff23bb5c,j38_release)(token);
    if(!msg || (msg&3)) return 12;
    for(unsigned t=0;t<250 && !e->seen;t++) j38_sleep(10);
    if(!e->seen) return 13; /* do not reclaim an outstanding request */
    D5_FENCE();
    j38.status[i]=e->status;
    j38.us[i]=e->us-start;
    j38.callbacks+=e->seen;
    J38_FN(0xff23b774,j38_release)(msg); /* worker context only */
    j38_sleep(50);
    if(e->status || e->seen!=1 || j38.us[i]>2000000) return 14;
    if(!j38_eligible(0)) return 15;
    j38.guard=j38_guards();
    return j38.guard ? 16 : 0;
}
/* Follow the ReDevelop owner. Its last release also retires nine auxiliary
 * messages. Do not take this path if any belongs to another client. */
static int J38_T j38_clear(void)
{
    j38.owner=RAM36(J38_REF);
    j38.blocker=10;
    if(RAM36(J38_AUX+44)) return 0;
    for(unsigned i=0;i<9;i++){
        if(RAM36(J38_AUX+4*i)!=7) {j38.blocker=i+1;return 0;}
    }
    j38.blocker=0;
    return 1;
}
static int J38_T j38_run(void)
{
    j38.phase=1;
    j38.small=GetFreeMemForMalloc();
    j38.heap=GetFreeMemForAllocateMemory();
    extern int studio_lab_max_region(void);
    j38.largest=studio_lab_max_region();
    j38.before=RAM36(J38_PLAY+44);
    if(!j38_eligible(-1)) return 1;
    j38_sleep(60);
    if(!j38_eligible(-1) || !j38_clear()) return 2;
    unsigned char *p=__mem_malloc(J38_SIZE+255,MEM_DMA|MEM_LAB_PIN,__FILE__,__LINE__);
    if(!p) return 3;
    j38_area=(unsigned char *)(((uintptr_t)p+255)&~(uintptr_t)255);
    if((uintptr_t)j38_area<0x40010000u || (uintptr_t)j38_area>0x50000000u-J38_SIZE) return 4;
    memset(j38_area,0xa5,J38_SIZE);
    memset(j38_in(),0,J38_IN);
    memset(j38_out(),0,J38_CAP);
    memcpy(j38_in(),chart38,sizeof(chart38));
    j38_suite=j38_new(j38_in());
    if(!j38_suite || j38_suite[1]!=J38_IN || j38_suite[2]!=1) return 5;
    j38.available=GetFreeMemForAllocateMemory();
    if(!j38_eligible(-1) || !j38_clear()) return 6;
    J38_FN(0xff3fb664,j38_life)(); /* service resume, never set flags ourselves */
    j38.acquired=RAM36(J38_REF);
    if(j38.acquired!=1) return 7;
    for(unsigned t=0;t<100 && RAM36(J38_PLAY+44) && RAM36(J38_REF)==1;t++){
        j38_sleep(10);
        j38.wait_ms+=10;
    }
    j38_sleep(30);
    if(!j38_eligible(0) || !j38_clear()) return 8;
    j38.phase=2;
    unsigned dec[]={ (unsigned)j38_suite,sizeof(chart38),160,120,1,(unsigned)j38_y(),
                     160,0,0,160,120,1,1,1,1,1,1 };
    int rc=j38_job(0,dec);
    if(rc) return rc;
    j38.phase=3;
    /* A suspended service can signal success without writing a pixel.
     * Validate every UYVY sample before touching a separate encoder input. */
    unsigned char *s=j38_y(),*d=j38_color();
    for(unsigned y=0;y<120;y++) for(unsigned x=0;x<160;x+=2){
        unsigned col=x/16,row=y/8;
        int lum=48+16*((col+row*3)%10);
        int want[]={-32+8*(int)((col*5+row)%9),lum,-28+8*(int)((col+row*2)%8),lum};
        for(unsigned k=0;k<4;k++){
            int v=(k&1)?*s:(signed char)*s;
            int delta=v-want[k];
            unsigned error=delta<0?-delta:delta;
            if(error>j38.delta) j38.delta=error;
            /* Fixed, bounded grading witness (Cb -5, Y +8, Cr +5). */
            *d++=v+((k&1)?8:k?5:-5);
            s++;
        }
    }
    if(j38.delta>2) return 17;
    j38.phase=4;
    j38_len=0xffffffffu;
    unsigned enc[]={1,(unsigned)j38_color(),160,0,0,160,120,1,1,8,8,
                    (unsigned)j38_out(),J38_CAP,0,2,(unsigned)&j38_len};
    rc=j38_job(1,enc);
    if(rc) return rc+20;
    j38.phase=5;
    unsigned n=j38.length=j38_len;
    if(n<591 || n>=J38_CAP) return 37;
    p=j38_out();
    j38.head=(p[0]<<8)|p[1];
    j38.tail=(p[n-2]<<8)|p[n-1];
    if(j38.head!=0xffd8 || j38.tail!=0xffd9) return 38;
    j38_sleep(80);
    if(!j38_eligible(0) || n!=j38_len || j38_guards() ||
       j38_e[0].seen!=1 || j38_e[1].seen!=1) return 39;
    j38.phase=6;
    return 0;
}
static void j38_task(void *unused)
{
    (void)unused;
    j38.fail=j38_run();
    /* Never release while a job may still own its message.  Leave the
     * isolated session pinned on timeout, concurrency or uncertain state. */
    if(j38.acquired==1 && j38.callbacks==j38.attempts &&
       (!j38.fail || j38.fail==17 || j38.fail==37 || j38.fail==38) &&
       j38_eligible(0) && j38_clear()) {
        J38_FN(0xff3fb680,j38_life)();
        j38.released=1;
        j38_sleep(60);
    }
    j38.owner=RAM36(J38_REF);
    j38.after=RAM36(J38_PLAY+44);
    j38.final=RAM36(J38_PLAY+8)|RAM36(J38_PLAY+32);
    if(!j38.fail && (!j38.released || j38.owner || j38.after!=65536 || j38.final))
        j38.fail=42;
    D5_FENCE();
    j38.done=1;
}
static int __attribute__((noinline)) j38_start(void)
{
    if(j38_used || !h34_enabled() || d5_active || GetFreeMemForMalloc()<20480) return 3;
    j38_epoch=rs_epoch;
    j38.magic=0x38334a49;
    j38.seq=rs_seq;
    j38_used=1;
    if(!d5_begin(rs_seq)) { j38.fail=40; j38.done=1;return 4; }
    unsigned task=task_create("StudioChart",0x1c,0x4000,j38_task,0);
    if(!task || (task&1)) { j38.fail=41;j38.done=1;return 4; }
    return 2;
}
static int __attribute__((noinline)) j38_read(void *buf,unsigned off,unsigned n,unsigned id)
{
    if(!j38_used || !h34_enabled() || j38_epoch!=sl_epoch || j38.seq!=rs_seq) return 0;
    if(id==J38_INFO && !off && n==sizeof(j38)) {
        unsigned key=cli();
        memcpy(buf,&j38,n);
        sei(key);
        return 1;
    }
    if(!j38.done || d5_active || j38.guard) return 0;
    D5_FENCE();
    if(j38.phase>=3 && id==J38_YUV && off<J38_PIX && n<=J38_PIX-off)
        memcpy(buf,j38_y()+off,n);
    else if(!j38.fail && j38.phase==6 && id==J38_JPG && off<j38.length && n<=j38.length-off)
        memcpy(buf,j38_out()+off,n);
    else return 0;
    return 1;
}
#endif
