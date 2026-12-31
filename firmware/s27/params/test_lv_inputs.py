#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host-only S27 LV routing checks. No ROM and no camera access."""
from pathlib import Path
import re
import subprocess
import tempfile

src=(Path(__file__).resolve().parents[1]/'src/controls/film_lv.inc').read_text()
def sub(a,b):
    return src[src.index(a):src.index(b,src.index(a)+len(a))]

arm=sub('static int film_lv_armable(', 'static int film_lv_acquire(')
delay=sub('static unsigned film_lv_hold_ms(', 'int studio_lv_dialog(')
dial=sub('static void film_lv_turn_dial(', 'static int film_lv_begin(')
keys=src[src.index('static int film_lv_other_control('):]
codes=sorted(set(re.findall(r'\b(?:BGMT|GMT)_\w+',keys+dial)))
source=r'''
#include <stdint.h>
#include <stddef.h>
#include <assert.h>
#include <stdio.h>
#define COUNT(a) ((int)(sizeof(a)/sizeof((a)[0])))
#define MOD(x,m) ((((int)(x))%((int)(m))+(int)(m))%(int)(m))
#define IS_FAKE(e) ((e)->fake)
#define MLEV_STUDIO_FILM_HOLD (-20)
enum {FILM_BROWSE, FILM_ACCEPT, FILM_CANCEL, FILM_FINISH};
enum {''' + ','.join(codes)+r'''};
struct event { int type,param,arg,fake; };
static int studio_film_stock[11],studio_lv_hold,film_lv_hide,film_lv_action;
static int film_nav_held,film_lv_requested,film_lv_base,film_lv_chosen;
static int shooting_mode,film_set_mode,film_lv_mode,film_set_down,film_set_consumed;
static int gui_state,GUISTATE_IDLE,CURRENT_GUI_MODE,RECORDING,film_busy;
static int LV_NON_PAUSED=1,lv_dispsize=1,DISPLAY_IS_ON=1,studio_film_lv_enabled=1;
static int studio_film_busy,half,movie,power,menu;
static uint32_t film_set_time,film_release_time,film_lv_hud_change,film_lv_turn,t;
static const char *film_lv_message;
static int studio_film_powering_off(void) {return power;}
static int is_movie_mode(void) {return movie;}
static int studio_film_blocked(void) {return movie||half||power||RECORDING;}
static int gui_menu_shown(void) {return menu;}
static unsigned get_ms_clock(void) {return t;}
static int get_halfshutter_pressed(void) {return half;}
static int studio_preview_ready(void) {return 1;}
static int studio_film_current_id(void) {return 0;}
static int studio_film_lv_active(void) {return film_busy;}
static unsigned alarm;
#define delayed_call(delay,fn,token) (alarm=(delay))
''' + delay + arm + dial +r'''
static int film_lv_begin(struct event *e,int id,int menu) {
    assert(!id&&!menu);
    film_busy=1;film_lv_mode=shooting_mode;film_lv_action=FILM_BROWSE;
    if(e) film_lv_turn_dial(e,0);
    return 1;
}
''' + keys + r'''
static int fire(int key,int steps,int fake) {
    struct event e={0,key,steps,fake};
    return studio_film_lv_key(&e);
}
#define press(k) fire(BGMT_##k,1,0)
int main(void) {
    t=0xffffff00;
    /* Native controls are not consumed. */
    assert(press(PRESS_LEFT)&&press(UNPRESS_LEFT));
    assert(press(PRESS_RIGHT)&&press(UNPRESS_RIGHT));
    assert(press(WHEEL_LEFT)&&press(WHEEL_RIGHT));
    /* Unsupported contexts must not arm. */
    int *blocked[]={&movie,&half,&RECORDING,&power,&menu,&gui_state,&studio_film_busy};
    for(int i=0;i<COUNT(blocked);++i) {
        *blocked[i]=1;alarm=0;
        assert(press(PRESS_SET)&&!film_set_down&&!alarm&&press(UNPRESS_SET));
        *blocked[i]=0;
    }
    unsigned duration[]={320,500,850,0};
    for(int i=0;i<4;++i) {
        studio_lv_hold=i;alarm=0;
        assert(press(PRESS_SET)&&film_set_down==1&&alarm==duration[i]);
        t+=25;
        assert(!fire(MLEV_STUDIO_FILM_HOLD,0,1)&&!film_busy);
        t+=1000;
        assert(!fire(MLEV_STUDIO_FILM_HOLD,0,0)&&!film_busy);
        assert(!fire(MLEV_STUDIO_FILM_HOLD,0,1)&&film_busy==(i!=3));
        assert(press(UNPRESS_SET));
        film_busy=0;
    }
    assert(press(PRESS_SET)&&!press(WHEEL_RIGHT)&&film_busy&&film_lv_requested==1);
    assert(press(UNPRESS_SET));
    for(int stock=1;stock<=10;++stock)
        for(int n=1;n<=255;++n) {
            film_lv_requested=stock;
            assert(!fire(BGMT_WHEEL_LEFT,n,0));
            assert(film_lv_requested==1+((stock-1+260-n)%10));
            assert(!fire(BGMT_WHEEL_RIGHT,n,0)&&film_lv_requested==stock);
        }
    for(int i=0;i<5;++i) {
        assert(!press(PRESS_LEFT)&&film_lv_base);
        assert(!press(PRESS_RIGHT)&&film_lv_hide);
    }
    assert(!press(UNPRESS_LEFT)&&!film_lv_base&&film_lv_hide);
    assert(!press(UNPRESS_RIGHT)&&!film_nav_held);
    assert(!press(WHEEL_RIGHT)&&!film_lv_hide&&film_lv_requested==1);
    assert(!press(PRESS_UP)&&!press(PRESS_UP)&&film_lv_requested==10);
    assert(!press(UNPRESS_UP));
    assert(!press(PRESS_DOWN)&&!press(PRESS_DOWN)&&film_lv_requested==1);
    assert(!press(UNPRESS_DOWN));
    assert(!fire(MLEV_STUDIO_FILM_HOLD,0,1));
    assert(fire(BGMT_WHEEL_LEFT,1,1)&&film_lv_requested==1);
    assert(!press(PRESS_SET)&&film_lv_action==FILM_BROWSE&&!press(UNPRESS_SET));
    t+=90;
    assert(!press(PRESS_SET)&&film_lv_action==FILM_ACCEPT&&!press(UNPRESS_SET));
    assert(!press(WHEEL_RIGHT)&&film_lv_requested==1);
    film_lv_action=FILM_BROWSE;
    assert(press(PRESS_HALFSHUTTER)&&film_lv_action==FILM_CANCEL);
    film_lv_action=FILM_BROWSE;
    assert(!press(MENU)&&film_lv_action==FILM_CANCEL);
    puts("PASS S27 LV real key branch. Native, blocked, timer wrap, four delays, busy, repeat, 5100 dial clicks, stale events, SET, half, MENU.");
}
'''
with tempfile.TemporaryDirectory() as folder:
    exe=Path(folder)/"keys"
    subprocess.run(["gcc","-Wall","-Werror","-Wextra","-O2","-fsanitize=undefined,address","-fno-sanitize-recover=all","-no-pie","-x","c","-","-o",str(exe)],input=source,text=True,check=True)
    subprocess.run([str(exe)],check=True)
