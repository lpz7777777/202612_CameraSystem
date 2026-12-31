/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Guest-only wrapper. Driver calls in trial.inc dispatch to the unmodified
   ARM image. Only unrelated environmental dependencies are substituted. */
#include <stdint.h>
#define J38_TEST
#define J38_FN(a,t) ((t)(uintptr_t)(a))
#define RAM36(a) (*(volatile unsigned *)(a))
#define D5_FENCE() __asm__ volatile("" ::: "memory")
#define MEM_DMA 1
#define MEM_LAB_PIN 2
#define h34_enabled() 1
#define sl_grant(x,y) 1
#define rs_seq 77
#define rs_epoch 22
#define sl_epoch 22
#define rs_available() 1
#define sl_busy() 0
#define lab_error 0
#define ml_shutdown_requested 0
#define gui_menu_shown() 0
#define CURRENT_GUI_MODE 0
#define gui_state 0
#define sl_panel_on() 0
#define icu_uilock 95
#define battery_level_bars 3
#define GetFreeMemForMalloc() 35000
#define GetFreeMemForAllocateMemory() 1000000
#define GetMaxRegionForAllocateMemory() 800000
int studio_lab_max_region(void) { return 800000; }
#define job_user_pause 0
#define d5_active 0
#define d5_begin(s) 1
#define cli() 1
#define sei(key) ((void)key)
#define task_create(a,b,c,d,e) 2
#define CreateMemorySuite(a,b,c) J38_FN(0x8b7c, unsigned *(*)(void *, unsigned, unsigned))(a,b,c)
extern unsigned get_us_clock(void);
extern void msleep(unsigned n);
extern void *__mem_malloc(unsigned n,unsigned flags,const char *file,unsigned line);
extern void *memcpy(void *dst,const void *src,unsigned n);
extern void *memset(void *dst,int value,unsigned n);
#ifdef TRIAL_A
#include "../../../firmware/s38a/trial.inc"
#else
#include "../../../firmware/s38/trial.inc"
#endif

__attribute__((used)) struct j38_reply *drive(void)
{
    static struct j38_reply report;
    if (j38_start()!=2 || j38_start()!=3) return 0;
    j38_task((void*)0);
    if (!j38_read(&report,0,sizeof report,J38_INFO)) return 0;
    if (j38_start()!=3) return 0;
    if (j38_read((void*)0x230000,J38_PIX,1,J38_YUV)) return 0;
    if (j38_read((void*)0x240000,report.length,1,J38_JPG)) return 0;
    if (report.fail) {
        if (j38_read((void*)0x240000,0,1,J38_JPG)) return 0;
    } else {
        if (!j38_read((void*)0x230000,0,J38_PIX,J38_YUV)) return 0;
        if (!j38_read((void*)0x240000,0,report.length,J38_JPG)) return 0;
    }
    return &report;
}
