/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <limits.h>
#define CONFIG_INT(key,var,val) int var=val
#define BMPPITCH 960
#define BMP_HDMI_OFFSET (30*960+120)
#define BMP_VRAM_SIZE (540*960)
#define MIN(a,b) ((a)<(b)?(a):(b))
#define COLOR_BLACK 0
#define DISPLAY_STATEOBJ state
#define DISPLAY_IS_ON (*state)
#define PLAY_MODE PLAY_OR_QR_MODE
#define ml_shutdown_requested stopping
#define BMP_LOCK(x) { assert(!bmp_lock);bmp_lock=1; x; bmp_lock=0; }
static int config_dirty,config_autosave=1;
static int gui_state,icu_uilock,EXT_MONITOR_CONNECTED,display=1,*state=&display;
static unsigned sl_rx,q_review,studio_rt_epoch,studio_rt_flips,LCD_Palette[256*3];
static _Alignas(4096) unsigned char front[0x80000];
static uint8_t *bmp_vram_raw(void){return front+8+BMP_HDMI_OFFSET;}
struct card {int file_number;};
static struct card card={3182};
static struct card *get_shooting_card(void) {return card_ok?&card:NULL;}
#include "studio_link.inc"
/* A physical OFF between the initial grant check and the one-shot commit. */
static unsigned revoke_at;
static void interrupt_point(void) {
    if(revoke_at && !--revoke_at) rs_lab=0;
}
static int bmp_lock,dash_refresh,dash_committed,popup,theme;
static uint8_t surface[BMP_VRAM_SIZE], *dash_canvas=surface+BMP_HDMI_OFFSET,*target;
struct dash_data {int theme;};
static struct dash_data panel_read(void){return (struct dash_data){theme};}
static void studio_bmp_target(uint8_t *p){target=p;}
static void bmp_fill(int c,int x,int y,int w,int h){
    assert(bmp_lock && target==dash_canvas && !x && !y && w==720 && h==480);
    for(int i=0;i<h;i++)memset(target+i*960,c,w);
}
static void dashboard_image(int t){
    for(unsigned i=0;i<345600;i++)target[i/720*960+i%720]=(uint8_t)(i+t);
}
static void panel_render(struct dash_data *d,unsigned mask,int full){dashboard_image(d->theme);}
static void dash_render(struct dash_data *d){dashboard_image(0);}
static int studio_popup_active(void){return popup;}
static int fail_block=-1,shutdown_block=-1,pinned,high_water;
static void *pin(unsigned n,unsigned flags,const char *file,int line){
    assert(!bmp_lock && !critical && n==57600 && flags==(MEM_LAB_PIN|MEM_DMA));
    if (pinned==fail_block) return 0;
    if (pinned==shutdown_block) stopping=1;
    assert(++pinned<=6);
    if (high_water<pinned) high_water=pinned;
    return malloc(n);
}
static void unpin(void *p){
    assert(!bmp_lock && !critical && pinned>0 && p && !studio_lab_frame);pinned--;free(p);
}
#define __mem_malloc pin
#define __mem_free unpin
#include "rs_surface.inc"
#undef __mem_malloc
#undef __mem_free

enum {DRIVE_SINGLE=1,SHOOTMODE_M=1,SHOOTMODE_AV,SHOOTMODE_TV,SHOOTMODE_P,
      BGMT_PLAY=44,ST_QUICK=9};
static int drive_mode=1,shooting_mode=1,avail_shot=33,burst_count=2,ready=1,bulb,mlu;
static int menu_sem=1,gui_sem=1,studio_preview,menu_redraw_blocked,studio_menu_opening;
static int SUBMENU_OR_EDIT,menu_lv_transparent_mode,menu_help_active,customize_mode;
static int junkie_mode,studio_style=1,menu_first_by_icon,menu_damage,menu_needs_full_redraw;
static int menu_lock,lock_busy,menu_redraw_cancel,drop_draw,dialog=1;
static int shots,plays,tab_moves,row_moves,redraws;
static int take_semaphore(int sem,unsigned timeout){
    assert(!menu_lock && sem==1 && timeout);
    if(lock_busy)return 1;
    menu_lock=1;return 0;
}
static void give_semaphore(int sem){assert(menu_lock && sem==1);menu_lock=0;}
static int studio_draw_menus(void *sub){
    assert(menu_lock && bmp_lock && !sub);
    if(drop_draw){menu_redraw_cancel=1;return 1;}
    dashboard_image(12);return 1;
}
struct menu {int icon;};
static struct menu m;
static void reorder_quick(void){}
static void select_menu_by_icon(int icon){m.icon=icon;}
static struct menu *get_selected_toplevel_menu(void){return &m;}
static void menu_move(struct menu *menu,int dir){assert(menu==&m);tab_moves+=dir;}
static void menu_entry_move(struct menu *menu,int dir){assert(menu==&m);row_moves+=dir;}
static void menu_redraw(void){redraws++;}
static void menu_make_sure_selection_is_valid(void){}
static void gui_stop_menu(void){assert(menu_shown);menu_shown=0;}
static void gui_open_menu(void){assert(!menu_shown);menu_shown=1;}
static int studio_shoot_dialog(void){return dialog;}
static void fake_simple_button(int button){assert(button==BGMT_PLAY);plays++;}
static int job_state_ready_to_take_pic(void){return ready;}
static int is_bulb_mode(void){return bulb;}
static int get_mlu(void){return mlu;}
static void call(const char *s){assert(!strcmp(s,"Release"));shots++;}
#include "rs_worker.inc"
