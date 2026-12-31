/* SPDX-License-Identifier: GPL-2.0-or-later
 * One disposition per event. Keep Canon's SET pair intact across the
 * transient LV menu. ML modules see only unconsumed input as before. */
#include "studio_runtime.h"
extern void studio_lab_probe(void);
extern int studio_pop_event(struct event *);
extern int studio_dashboard_event(int key);
enum { ST_KEY_CONSUMED=0, ST_KEY_CANON=1, ST_KEY_CONTINUE=2 };
static int studio_route_key(struct event *event)
{
    int key=event->param;
    int physical=key>=0 && key!=GMT_OLC_INFO_CHANGED && !IS_FAKE(event);
    int half=physical && key==BGMT_PRESS_HALFSHUTTER;
    unsigned start=half?(unsigned)get_us_clock():0;
    if (half) studio_lab_probe();
    int route=ST_RT_CANON;
    int result=ST_KEY_CONSUMED;
    if (!studio_pop_event(event)) route=ST_RT_POP;
    else if (!studio_dashboard_event(key)) route=ST_RT_DASH;
    else if (!studio_film_lv_key(event)) route=ST_RT_LIVE;
    else if (key==BGMT_UNPRESS_SET && studio_film_lv_active() && physical)
        result=ST_KEY_CANON;
    else result=ST_KEY_CONTINUE;
    if (physical)
        studio_rt_trace(ST_EV_INPUT,key,(route<<4)|result);
    if (half) studio_latency_record(1,(unsigned)get_us_clock()-start);
    return result;
}
