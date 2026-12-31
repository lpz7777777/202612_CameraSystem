/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <stdio.h>
#include <string.h>
static struct {int mem_used,num_blocks;} allocators[]={{12,2},{53,1},{7,1},{20,2}};
static int sem,lock,fail;
static int *mem_sem;
static int take_semaphore(int *s,int ms) {assert(s==&sem && ms==1 && !lock);if(fail)return 1;lock=1;return 0;}
static void give_semaphore(int *s) {assert(s==&sem && lock);lock=0;}
static int GetFreeMemForMalloc(void){assert(!lock);return 100;}
static int GetFreeMemForAllocateMemory(void){assert(!lock);return 91;}
static int GetMaxRegionForAllocateMemory(void){assert(!lock);return 75;}
#include "jp_memory.inc"
static int busy,lab_running,lab_paused,lab_shooting,half,stop,studio_film_busy;
static int menu,CURRENT_GUI_MODE,studio_direct_quick,dialog,PLAY_OR_QR_MODE,RECORDING;
static int lv,sensor_cleaning,ml_shutdown_requested,movie,DISPLAY_IS_ON;
static struct {int job_state;} lens_info;
#define GUIMODE_ML_MENU 2
#define lab_busy() busy
#define lab_stopping() stop
#define get_halfshutter_pressed() half
#define gui_menu_shown() menu
#define studio_shoot_dialog() (dialog && !CURRENT_GUI_MODE)
#define is_movie_mode() movie
#include "jp_snapshot.inc"
int main(void)
{
 unsigned o[13]={0};o[12]=33;
 assert(!studio_jp_snapshot(o,12));
 mem_sem=&sem;
 assert(!studio_jp_snapshot(o,11) && !studio_jp_snapshot(NULL,12));
 fail=1;assert(!studio_jp_snapshot(o,12));fail=0;
 jp_allocations=14;jp_releases=8;jp_pool_allocs=5;jp_pool_frees=2;
 unsigned expected[]={100,91,75,92,6,27,14,8,5,2,0,0,33};
 assert(studio_jp_snapshot(o,12) && !memcmp(expected,o,sizeof(o)));
 menu=DISPLAY_IS_ON=1;
 assert(studio_jp_snapshot(o,12) && !o[11]);
 studio_direct_quick=1;
 assert(studio_jp_snapshot(o,12) && !o[11]);
 dialog=1;
 assert(studio_jp_snapshot(o,12) && o[11]==1);
 CURRENT_GUI_MODE=1;
 assert(studio_jp_snapshot(o,12) && !o[11]);
 menu=0;CURRENT_GUI_MODE=2;
 assert(studio_jp_snapshot(o,12) && !o[11]);
 menu=1;
 int *v[]={&busy,&lab_running,&lab_paused,&lab_shooting,&half,&stop,&studio_film_busy,
   &lens_info.job_state,&PLAY_OR_QR_MODE,&RECORDING,&lv,&sensor_cleaning,&ml_shutdown_requested,&movie};
 for (int direct=0;direct<=1;direct++) {
   studio_direct_quick=direct;CURRENT_GUI_MODE=direct?0:2;
   assert(studio_jp_snapshot(o,12) && o[11]==1);
   for (unsigned i=0;i<sizeof(v)/sizeof(v[0]);i++) {
     *v[i]=1;
     assert(studio_jp_snapshot(o,12) && !(o[11]&1));
     if (i<7) assert(o[11]==(2u<<i));
     *v[i]=0;
   }
 }
 puts("PASS core: bounded lock, buffer length, 12-word ABI, direct and hosted menus, 28 blocked states");
}
