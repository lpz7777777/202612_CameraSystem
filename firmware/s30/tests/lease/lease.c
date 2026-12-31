/* SPDX-License-Identifier: GPL-2.0-or-later
 * Appended by run.py to the in-memory copy of firmware/link/ptp/check.c.
 * Persist only the simulated config value, never a token or PTP request.
 */
#include <limits.h>
_Static_assert(UINT_MAX==UINT32_MAX && SL_LEASE_MS==600000, "lease clock");
static int saved;

static void restart_at(unsigned now)
{
    assert(!sl_held && !critical && !opened && !allocs);
    sl_epoch=sl_access=sl_since=0;
    clock_ms=now;
    stopping=cancel=stall=staged=0;
    lab_job_done=lab_head=lab_tail=0;
    config_dirty=0;
    sl_set_key=get_current_task_id();
    menu_shown=1;
    sl_keep=saved;
    studio_link_boot();
    assert(!sl_held && !critical);
}
static void menu_exit(void)
{
    /* Model the save gate checked in menu.c. No actual config parser or card. */
    if (config_autosave && config_dirty && !RECORDING && !stopping)
    {
        saved=sl_keep;
        config_dirty=0;
    }
}
static void set_saved(void) {sl_persistent_menu[0].select(NULL,1);}
static void set_temporary(void) {studio_link_menu[0].select(NULL,1);}

static void expect(unsigned mode,unsigned keep,unsigned ttl,unsigned busy)
{
    char label[16], fields[96];
    sl_show(NULL,label);
    assert(!strcmp(label,mode==2?(keep?"Upload+":"Upload"):mode?(keep?"Read+":"Read"):"OFF"));
    sl_persistent_menu[0].update(NULL,label);
    assert(!strcmp(label,keep==2?"Upload":keep?"Read":"OFF"));
    request(1,0,0,0,0,PTP_RC_OK);puts(data);
    assert(sl_access==mode && sl_keep==(int)keep && !sl_held);
    if (!mode)
    {
        assert(!strcmp(data,"{\"magic\":\"SLK1\",\"build\":\"S30\",\"token\":0,\"write\":0}"));
        return;
    }
    assert(sl_epoch && sl_epoch<=INT_MAX);
    snprintf(fields,sizeof(fields),"\"token\":%u,\"write\":%u,",sl_epoch,mode==2);
    assert(strstr(data,fields));
    snprintf(fields,sizeof(fields),"\"ttl\":%u,\"persistent\":%u,\"busy\":%u,",ttl,!!keep,busy);
    assert(strstr(data,fields));
}
static void defaults_and_lease(void)
{
    const int invalid[]={0,-1,3,42,INT_MIN,INT_MAX};
    for (size_t i=0;i<sizeof(invalid)/sizeof(*invalid);i++)
    {
        saved=invalid[i];restart_at(i);
        expect(0,0,0,0);request(2,1,0,0,1,SL_DENIED);request(4,1,0,1,1,SL_DENIED);
    }
    saved=0;
    const unsigned start[]={0,INT_MAX,UINT_MAX-124u,UINT_MAX};
    for (size_t i=0;i<sizeof(start)/sizeof(*start);i++)
    {
        restart_at(start[i]);set_temporary();set_temporary();expect(2,0,600,0);
        clock_ms+=1000;expect(2,0,599,0);
        clock_ms+=598999;expect(2,0,1,0);
        ASK(2,1,0,0,PTP_RC_OK);
        clock_ms++;
        ASK(2,1,0,0,SL_DENIED);expect(0,0,0,0);
        menu_exit();assert(!saved && !config_dirty);
    }
    puts("PASS OFF, malformed config, temporary grant TTL at 599999/600000 ms and rollover");
}
static void grants(void)
{
    restart_at(UINT_MAX-1000);
    sl_set_key=0;set_saved();sl_set_key=42;set_saved();
    sl_set_key=41;menu_shown=0;set_saved();menu_shown=1;
    int *blocked[]={&movie,&lv,&RECORDING,&PLAY_OR_QR_MODE};
    for (unsigned i=0;i<sizeof(blocked)/sizeof(*blocked);i++)
    {
        *blocked[i]=1;set_saved();*blocked[i]=0;
        assert(!sl_keep && !sl_access && !config_dirty);
    }
    set_saved();assert(config_dirty);expect(1,1,0,0);
    menu_exit();assert(saved==1 && !config_dirty);
    clock_ms+=SL_LEASE_MS;expect(1,1,0,0);
    restart_at(100);expect(1,1,0,0);
    ASK(3,1,0,128,PTP_RC_OK);
    int n=recv_calls;
    ASK(4,128,0,128,SL_DENIED);ASK(5,0,0,0,SL_DENIED);
    assert(n==recv_calls && !staged);
    unsigned read_token=sl_epoch;
    set_saved();expect(2,2,0,0);assert(config_dirty);
    request(4,128,0,128,read_token,SL_DENIED);
    menu_exit();assert(saved==2 && !config_dirty);
    restart_at(UINT_MAX-3000);expect(2,2,0,0);
    announced=128;stall=1;ASK(4,128,0,128,PTP_RC_OK);stall=0;
    assert(staged==128);expect(2,2,0,0);
    ASK(5,0,0,0,PTP_RC_OK);assert(!staged);
    clock_ms+=7200000;expect(2,2,0,0);
    sl_disable();expect(0,2,0,0);ASK(2,1,0,0,SL_DENIED);
    restart_at(6000);expect(2,2,0,0);
    set_saved();assert(config_dirty);expect(0,0,0,0);
    menu_exit();assert(!saved);restart_at(741);expect(0,0,0,0);
    set_saved();menu_exit();set_temporary();assert(config_dirty);
    menu_exit();restart_at(742);expect(0,0,0,0);
    puts("PASS physical SET gate, Read/Upload permissions, saved modes across reboot, updater stop, both OFF controls");
}
static void busy_and_shutdown(void)
{
    saved=2;restart_at(1000);announced=128;
    int *blocked[]={&lab_shooting,&lab_running,&studio_film_busy,&lab_publishing,&sensor_cleaning,
                    &lv,&LV_PAUSED,&movie,&shutter,&RECORDING,&interval,&PLAY_OR_QR_MODE,&CURRENT_GUI_MODE};
    int n=recv_calls;
    for (unsigned i=0;i<sizeof(blocked)/sizeof(*blocked);i++)
    {
        *blocked[i]=1;expect(2,2,0,1);
        ASK(3,1,0,128,SL_BUSY);ASK(4,128,0,128,SL_BUSY);ASK(5,0,0,0,SL_BUSY);
        *blocked[i]=0;
    }
    assert(n==recv_calls && !staged);
    stall=2;ASK(4,128,0,128,SL_BUSY);stall=lab_shooting=0;
    stall=4;ASK(4,128,0,128,SL_DENIED);assert(!staged && stopping);
    ASK(4,128,0,128,SL_BUSY);ASK(5,0,0,0,SL_BUSY);
    ASK(3,1,0,128,SL_BUSY);request(1,0,0,0,0,SL_BUSY);
    restart_at(304);stall=4;ASK(3,1,0,128,PTP_RC_ERROR);assert(stopping && !sent);
    for (unsigned via_saved=0;via_saved<2;via_saved++)
    {
        saved=2;restart_at(2000);
        cancel=!via_saved;stall=via_saved?5:0;
        ASK(4,128,0,128,SL_DENIED);assert(!staged && config_dirty);
        menu_exit();assert(!saved);restart_at(2001);expect(0,0,0,0);
    }
    puts("PASS 13 busy states, capture during receive, shutdown before/during read and write, both mid-RX cancellations");
}
static void unsaved_config(void)
{
    saved=0;restart_at(500);
    config_autosave=0;set_saved();menu_exit();assert(!saved);
    restart_at(501);expect(0,0,0,0);
    saved=2;restart_at(502);set_temporary();expect(0,0,0,0);menu_exit();
    if (saved==2)
        puts("NOTE autosave disabled: OFF is immediate in RAM; unchanged saved Upload would return on boot");
    config_autosave=1;
    restart_at(503);if (sl_access) set_temporary();
    menu_exit();restart_at(504);expect(0,0,0,0);
}
int main(void)
{
    original_checks();
    unsigned baseline=replies;
    defaults_and_lease();grants();busy_and_shutdown();unsaved_config();
    assert(!critical && !opened && !allocs && !sl_held);
    printf("PASS %u S30-specific PTP requests (%u total); no retained handles or claims\n",
           replies-baseline,replies);
}
