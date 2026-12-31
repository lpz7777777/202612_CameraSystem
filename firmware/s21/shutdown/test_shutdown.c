/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host mocks. test_shutdown.py inserts the real callbacks and gates. */
#include <assert.h>
#include <stdio.h>
#define CONFIG_700D_115 1
#define PROP_HANDLER(n) static void n(unsigned *buf)
#define PROP_ICU_AUTO_POWEROFF 10
#define GMT_GUICMD_START_AS_CHECK 95
#define GMT_GUICMD_OPEN_SLOT_COVER 91
#define GMT_GUICMD_LOCK_OFF 89
#define delayed_call(delay, fn, param) ((void)0)
#define info_led_on() ((void)0)
#define info_led_off() ((void)0)
#define _card_led_on() ((void)0)
#define _card_led_off() ((void)0)
struct event {int param;};
struct lab_io {void *push; unsigned token, pending; int error;};
enum {LAB_WORK,LAB_WATCH};
static unsigned clocks,wakes[2],irq,held,calls,prolongs,writes,suspends;
static volatile int pre_shutdown_requested;
static int ml_started,ml_shutdown_requested,sensor_cleaning,prop_ready,can_work;
static unsigned lab_cancel;
static struct {unsigned wait;} lab_diag;
static unsigned cli(void) {assert(!irq);irq=1;return 1;}
static void sei(unsigned flags) {assert(irq && flags);irq=0;}
static void lab_signal(int which) {assert(!irq && which>=0 && which<2);wakes[which]++;}
int studio_pop_scalar(unsigned n) {assert(n==PROP_ICU_AUTO_POWEROFF);return prop_ready;}
void studio_dashboard_suspend(void) {suspends++;}
static void powersave_prolong(void) {assert(!irq);prolongs++;}
static void ml_shutdown(void) {ml_shutdown_requested=1;calls++;}
static int get_shooting_card(void) {return 2;}
static int get_ml_card(void) {return 2;}
static int rt_can_develop(int commit) {(void)commit;return can_work;}
static unsigned get_ms_clock(void) {return clocks;}
extern void studio_lab_quiesce(unsigned kind);
static void rt_wait_worker(int commit,unsigned token)
{
    (void)commit;(void)token;assert(!held);held++;clocks+=9;
    studio_lab_quiesce(2);
}
static int lab_transfer(struct lab_io *io,void *p,unsigned size,int write)
{
    (void)io;(void)p;assert(write);writes++;return size;
}
// HERE
int main(void)
{
    unsigned msg=4;
    lab_power_tick(0);
    assert(!prolongs && lab_stopping());
    ml_started=1;
    lab_power_tick(30);assert(!prolongs);
    prop_ready=1;
    lab_power_tick(3000);lab_power_tick(3100);lab_power_tick(6999);assert(prolongs==1);
    lab_power_tick(7000);assert(prolongs==2);
    lab_power_tick(0xffffff00u);lab_power_tick(1000);assert(prolongs==3);
    lab_power_tick(4000);assert(prolongs==4);
    PROP_TERMINATE_SHUT_REQ(&msg);
    msg=~0u;PROP_ABORT(&msg);
    assert(!lab_stopping() && !studio_lab_shutdown_hits && calls==0);
    struct event event={4};
    assert(on_gui(&event)==1 && !suspends);
    int keys[]={89,91,95};
    struct lab_io io={0,0,32,0};
    for(unsigned i=0;i<3;i++){
        event.param=keys[i];assert(on_gui(&event)==1);
        assert(suspends==i+1 && lab_stopping() && studio_lab_shutdown_kind==1);
        lab_power_tick(8100);assert(prolongs==4);
        assert(!lab_flush(&io) && !writes && io.pending==32);
        assert(!lab_pause(0,1) && !held);
        sensor_cleaning=1;reset_pre_shutdown_flag_step();assert(pre_shutdown_requested==4);
        sensor_cleaning=0;
        for(int j=0;j<4;j++)reset_pre_shutdown_flag_step();
        assert(!lab_stopping());
    }
    assert(lab_flush(&io) && writes==1 && !io.pending);
    assert(!lab_pause(0,1) && held==1 && lab_diag.wait==9);
    assert(lab_stopping() && studio_lab_shutdown_kind==2);
    io.pending=41;assert(!lab_flush(&io) && writes==1);
    studio_lab_shutdown_kind=0;
    msg=3;PROP_TERMINATE_SHUT_REQ(&msg);
    assert(lab_stopping() && !calls && !ml_shutdown_requested);
    studio_lab_shutdown_kind=0;
    msg=0;PROP_TERMINATE_SHUT_REQ(&msg);
    assert(calls==1 && ml_shutdown_requested && lab_stopping());
    ml_shutdown_requested=0;studio_lab_shutdown_kind=0;
    msg=1;PROP_ABORT(&msg);assert(lab_stopping());
    msg=0;PROP_TERMINATE_SHUT_REQ(&msg);
    assert(studio_lab_shutdown_kind==3 && calls==2);
    assert(on_gui(&event)==1 && studio_lab_shutdown_kind==3);
    lab_power_tick(12000);assert(prolongs==4);
    assert(studio_lab_shutdown_hits==9 && wakes[0]==9 && wakes[1]==9);
    puts("PASS GUI 89/91/95, transient expiry, shutdown 0/3/4, abort, worker wake, I/O gate, timer rollover");
    return 0;
}
