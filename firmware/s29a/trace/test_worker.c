/* SPDX-License-Identifier: GPL-2.0-or-later
 * Deterministic host harness. Pulls in the device worker unmodified; all
 * DryOS services including file access are simulated in memory. */
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
enum {MODULE_KEY_PRESS_HALFSHUTTER=1,MODULE_KEY_PRESS_FULLSHUTTER=3,
      MODULE_KEY_PRESS_SET=9,MODULE_KEY_MENU=22,MODULE_KEY_PLAY=24,MODULE_KEY_TRASH=25,MODULE_KEY_LV=28};
enum {MEM_LAB_PIN=16,MEM_DMA=1,O_RDONLY=0,O_SYNC=1};
enum { IDLE, DELAY, EDIT, TOUCH, NO_KEY, NO_VIEW, HALF_WAIT, HALF_CAPTURE, HALF_RETURN,
       TRASH_CANON, UNSAFE, RACE, NO_TRASH, NO_MEMORY, TIMER_FAIL, NO_IRQ, NO_RETURN,
       EARLY, STOP, JOB, CORRUPT, FULL, LONG_EDIT, MARK_LIMIT, BAD_SNAPSHOT, BUSY_SAVE, NO_ROOM, QUICK, FALSE_QUICK, JOB_PAUSE,
       KEY_RACE, BAD_MEM, TIMER_OVERRUN, WIDTH, SHUTTER, VIDEO };
static int scenario, gui_state, mode, ml, ml_shutdown_requested, lv, sensor_cleaning;
static volatile int studio_lab_state;
static unsigned now, irq, firing, requested, writes, opens, readpos, bytes, allocs, frees, calls;
static unsigned char disk[70000];
static int is_movie_mode(void){return 0;}
static int get_halfshutter_pressed(void){return 0;}
static int is_play_mode(void){return mode==1;}
static int get_gui_mode(void){return mode;}
static int gui_menu_shown(void){return ml;}
static int job_state_ready_to_take_pic(void){return 1;}
static unsigned get_ms_clock(void){return 0xffffff00u+now;}
static unsigned digi(void){return (now*1000+((calls++&1)?9:0))&0xfffff;}
#define GET_DIGIC_TIMER digi
static unsigned jp_clock(void){return scenario!=IDLE;}
static unsigned jp_active(unsigned c){
    assert(jp_clock());
    if (scenario==FULL) return (now/2)&1;
    return mode && scenario!=TOUCH && now%200<50 && (c==18 || c==25);
}
static unsigned jp_link(unsigned id){assert(jp_clock());return id==5?7:id==18?3:0;}
static unsigned jp_dim(unsigned c,unsigned off){assert(jp_clock());return off==16?(31u<<16)|10368:0;}
static void NotifyBox(int t,const char *s,...){assert(!irq);}
static void *get_ml_card(void){return disk;}
static int get_free_space_32k(void *p){return scenario==NO_ROOM?1:4096;}
static int is_dir(const char *s){return !strcmp(s,"ML/LOGS");}
static void msleep(unsigned);
typedef void (*handler)(int,void*);
static handler callback;
static void *cookie;
static int SetHPTimerAfterNow(int us,handler cb,handler over,void *arg){
    assert(us==2000 && !firing && scenario!=EDIT && scenario!=TOUCH && scenario!=LONG_EDIT);
    requested++;
    if (scenario==TIMER_FAIL) return 1;
    callback=cb;cookie=arg;firing=now+2;return 0;
}
static void *__mem_malloc(unsigned n,unsigned flags,const char *f,int l){
    assert(!irq && n==68800 && flags==17 && allocs==0);
    if (scenario==NO_MEMORY) return NULL;
    allocs++;return malloc(n);
}
static void __mem_free(void *p){assert(!irq && allocs==1 && !frees);frees++;free(p);}
static void safe(void);
static void gui_interact(void);
static FILE *studio_create_file(const char *s){
    safe();assert(!strcmp(s,"ML/LOGS/JP000001.BIN"));opens++;return stdout;
}
static int FIO_GetFileSize(const char *s,uint32_t *n){
    safe();*n=bytes;return !strcmp(s,"ML/LOGS/JP000000.BIN") || bytes ? 0:1;
}
static FILE *FIO_OpenFile(const char *s,int flags){safe();return bytes?stdout:NULL;}
static void FIO_CloseFile(FILE *f){assert(f==stdout);}
static int FIO_WriteFile(FILE *f,const void *p,int n){
    safe();assert(bytes+n<=sizeof(disk) && n<=8192);
    memcpy(disk+bytes,p,n);bytes+=n;writes++;
    if(scenario==RACE){ml=0;mode=2;gui_state=1;}
    if(scenario==KEY_RACE) gui_interact();
    return n;
}
static int FIO_ReadFile(FILE *f,void *p,int n){
    safe();assert(readpos+n<=bytes);
    memcpy(p,disk+readpos,n);readpos+=n;
    if(scenario==CORRUPT) ((unsigned char*)p)[n-1]^=32;
    return n;
}
#include "worker.inc"
static void gui_interact(void){assert(jp_key(15)==1);}
static void safe(void){
    assert(!irq && !token && phase==JP_SAVING && save_key && ml && (mode==2 || scenario==QUICK) && !is_play_mode());
    assert(scenario!=BUSY_SAVE && scenario!=UNSAFE && scenario!=NO_KEY && scenario!=NO_RETURN);
}
int studio_jp_snapshot(unsigned *v,unsigned n){
    assert(!irq && n==12);
    if(scenario==BAD_SNAPSHOT || (scenario==BAD_MEM && phase==JP_RECORDING && now<1800)) return 0;
    memset(v,0,48);
    v[0]=58000-now%501;v[1]=2700000-allocs*68800;v[2]=1600000;
    v[3]=allocs*68800;v[4]=allocs;
    v[6]=0xfffffffcu+now/500+allocs;v[7]=0xfffffffcu+now/500;
    if(scenario==EDIT){ v[8]=now/500;v[9]=now/500; }
    if(scenario==BUSY_SAVE && ml) v[10]=1;
    if(scenario==EDIT && mode==2 && !ml && now<3900) v[10]=4;
    v[11]=ml && (mode==2 || scenario==QUICK) && scenario!=UNSAFE && !v[10];
    if (scenario==JOB_PAUSE) v[11]=8;
    return 1;
}
static void button(unsigned k){assert(jp_key(k)==1);}
static void msleep(unsigned n){
    for(unsigned i=0;i<n;i++){
        now++;assert(now<235000);
        if (now==30) ml=0;
        if (now==90) mode=0;
        if (now==110) button(10);
        int idle=scenario==IDLE || scenario==HALF_RETURN || scenario==UNSAFE ||
                 scenario==NO_TRASH || scenario==TIMER_FAIL || scenario==NO_IRQ ||
                 scenario==NO_RETURN || scenario==BUSY_SAVE || scenario==NO_ROOM;
        int editing=scenario==EDIT || scenario==TOUCH || scenario==LONG_EDIT;
        unsigned trigger=scenario==DELAY?35000:800;
        unsigned returning=trigger+(scenario==LONG_EDIT?39500:4800);
        if(scenario==HALF_WAIT && now==450) button(1);
        if(scenario==NO_KEY || scenario==HALF_WAIT || scenario==EARLY){
            if(scenario==EARLY && now==2000){button(25);ml=1;mode=2;}
            continue;
        }
        if(now==trigger && !idle && scenario!=TOUCH) button(editing?22:24);
        if(now==trigger+60 && !idle && scenario!=NO_VIEW){mode=editing?2:1;gui_state=1;}
        if(now==trigger+200 && scenario==HALF_CAPTURE) button(1);
        if(now==trigger+200 && scenario==STOP) ml_shutdown_requested=1;
        if(now==trigger+200 && scenario==JOB) studio_lab_state=2;
        if(now==trigger+200 && scenario==TRASH_CANON){button(25);assert(!save_key);}
        if(now==trigger+350 && editing && scenario!=TOUCH) button(9);
        if(scenario==MARK_LIMIT && now>trigger+150 && now<returning && now%20==0) button(21);
        if(now==returning){mode=0;gui_state=0;}
        if(now==returning+300 && scenario!=HALF_RETURN && scenario!=NO_RETURN){
            if(scenario!=NO_TRASH) button(25);
            ml=1;
        }
        if(now==returning+380 && ml) mode=scenario==QUICK || scenario==FALSE_QUICK?0:scenario==WIDTH?3:2;
        if(scenario==SHUTTER && now==1000) button(3);
        if(scenario==VIDEO && now==1000) button(28);
        if(now==37000 && scenario==HALF_RETURN) button(1);
        if(firing==now && scenario!=NO_IRQ){
            firing=0;irq=1;
            if(scenario==TIMER_OVERRUN) jp_overrun(0,cookie);
            else callback(0,cookie);
            irq=0;
        }
    }
}
static void test(int id,unsigned expected,const char *out){
    scenario=id;gui_state=0;mode=2;ml=1;studio_lab_state=0;ml_shutdown_requested=0;
    now=irq=firing=requested=writes=opens=readpos=bytes=allocs=frees=calls=0;
    trigger_key=save_key=save_serial=key_serial=last_key=cancel=done=leaving=0;
    busy=1;phase=JP_SETUP;callback=NULL;
    unsigned profile=(id==IDLE || id==HALF_RETURN || id==UNSAFE || id==NO_TRASH ||
                      id==TIMER_FAIL || id==NO_IRQ || id==NO_RETURN || id==BUSY_SAVE || id==NO_ROOM)
                     ?4:id==TOUCH?3:(id==EDIT || id==LONG_EDIT)?2:1;
    jp_work((void*)(uintptr_t)profile);
    if(status!=expected) fprintf(stderr,"case=%d expected=%u got=%u now=%u\n",id,expected,status,now);
    assert(status==expected && !busy && !token && !phase && !run.p && frees==allocs);
    if(profile==2 || profile==3 || id==NO_KEY || id==HALF_WAIT || id==EARLY) assert(!requested);
    if(callback){callback(0,cookie);jp_overrun(0,cookie);}
    if(out){
        assert(bytes && opens==1 && writes>0 && readpos==bytes);
        FILE *f=fopen(out,"wb");assert(f);
        assert(fwrite(disk,1,bytes,f)==bytes);fclose(f);
    } else if(id==RACE || id==KEY_RACE) assert(writes==1 && readpos==0);
    else if(id==CORRUPT) assert(writes && bytes==readpos);
    else assert(!opens && !writes && !bytes);
    printf("PASS case=%d status=%u ms=%u bytes=%u irq_requests=%u\n",id,status,now,bytes,requested);
}
int main(void){
    test(IDLE,1,"idle.bin");test(DELAY,1,"delay.bin");test(EDIT,1,"edit.bin");test(TOUCH,9,"touch.bin");
    test(NO_KEY,7,NULL);test(NO_VIEW,8,NULL);test(HALF_WAIT,10,NULL);test(HALF_CAPTURE,10,NULL);
    test(HALF_RETURN,10,NULL);test(TRASH_CANON,1,"trash.bin");test(UNSAFE,6,NULL);
    test(RACE,5,NULL);test(NO_TRASH,6,NULL);test(NO_MEMORY,3,NULL);
    test(TIMER_FAIL,4,NULL);test(NO_IRQ,4,NULL);test(NO_RETURN,6,NULL);test(EARLY,7,NULL);
    test(STOP,2,NULL);test(JOB,2,NULL);test(CORRUPT,5,NULL);test(FULL,9,"full.bin");
    test(LONG_EDIT,1,"long.bin");test(MARK_LIMIT,1,"marks.bin");test(BAD_SNAPSHOT,2,NULL);
    test(BUSY_SAVE,6,NULL);test(NO_ROOM,5,NULL);
    test(QUICK,1,"quick.bin");test(FALSE_QUICK,6,NULL);test(JOB_PAUSE,6,NULL);
    test(KEY_RACE,5,NULL);test(BAD_MEM,1,"badmem.bin");
    test(TIMER_OVERRUN,8,NULL);test(WIDTH,6,NULL);test(SHUTTER,10,NULL);test(VIDEO,10,NULL);
    return 0;
}
