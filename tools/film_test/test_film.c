/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host-only camera harness for S3 film and Live View interactions.
 * The scheduler advances on msleep, with no camera, ROMs or SD access.
 */

#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <assert.h>
#include <stdlib.h>
#include "menu.h"
#include "picstyle.h"
#define CONFIG_700D_115
#define FEATURE_PICSTYLE
#define FEATURE_WHITE_BALANCE
#define NUM_PICSTYLES 10
#define MODEL_EOS_700D 0x80000326
#define CONFIG_INT(key, var, def) int var = def
#define ABS(X) abs(X)
#define streq(a, b) (!strcmp(a, b))
#define MOD(x, m) (((x) % (m) + (m)) % (m))
#define COERCE(x, a, b) ((x) < (a) ? (a) : (x) > (b) ? (b) : (x))
#define COUNT(a) (int)(sizeof(a) / sizeof((a)[0]))
#define SHOOTMODE_P 0
#define SHOOTMODE_M 3
#define bmp_printf(...) assert(0)
#define PROP_PICTURE_STYLE 1
#define PROP_WBS_BA 2
#define PROP_WBS_GM 3
int picstyle_of_user1, picstyle_of_user2, picstyle_of_user3;
char *user_picstyle_name_1 = "user1", *user_picstyle_name_2 = "user2",
     *user_picstyle_name_3 = "user3";
static struct
{
    unsigned picstyle;
    uint8_t raw_picstyle;
    int8_t wbs_gm, wbs_ba;
    int job_state;
} lens_info;
static struct menu_entry *entry_being_updated;
int config_autosave = 1, config_dirty, RECORDING, sensor_cleaning, ml_shutdown_requested,
    shooting_mode = 3, pic_quality = 0x70000;
uint32_t camera_model_id = MODEL_EOS_700D;
const char *firmware_version = "1.1.5";
int movie, half, interv, ready = 1, shown = 1, fail_task, drop, mode_switch;
#include "gui.h"
struct event
{
    int type, param;
    void *obj;
    int arg;
};
#define IS_FAKE(event) ((event)->arg == -123456)
#define LV_NON_PAUSED (lv && !lv_paused)
int lv = 1, lv_paused = 0, lv_dispsize = 1, dialog = 0, preshutdown = 0, redraws = 0, frames = 0;
int studio_film_powering_off(void) { return ml_shutdown_requested || preshutdown; }
int liveview_display_idle(void) { return LV_NON_PAUSED && !dialog && !shown; }
int display_idle(void) { return !dialog && !shown; }
void redraw(void) { redraws++; }
void studio_film_lv_draw(void);
uint32_t ms = 10000;
int get_ms_clock(void) { return (int)ms; }
void (*sched_tick)(void);
void (*deferred_fn)(void *);
void *deferred_arg;

int is_movie_mode(void) { return movie; }
int get_halfshutter_pressed(void) { return half; }
int is_intervalometer_running(void) { return interv; }
int studio_film_props_ready(void) { return ready; }
int gui_menu_shown(void) { return shown; }
void menu_redraw(void) {}
#ifdef S6_FILM
#define GUISTATE_IDLE 0
#define gui_state dialog
#define CURRENT_GUI_MODE (shown ? 91 : 0)
#define DISPLAY_IS_ON 1
#define SHOOTMODE_AV 2
static int preview_open, block_entry, not_ready, notifications;
static void (*timer_cb)(int, void *);
static void *timer_arg;
static int studio_preview_enter(void)
{
    assert(!preview_open);
    if (block_entry) return 0;
    shown = preview_open = 1;
    return 1;
}
static int studio_preview_ready(void)
{
    return preview_open && shown && !not_ready && !dialog && LV_NON_PAUSED;
}
static void studio_preview_leave(void)
{
    assert(preview_open);
    shown = preview_open = 0;
    if (!studio_film_powering_off()) redraw();
}
void NotifyBox(int timeout, char *fmt, ...)
{
    assert(timeout > 0 && fmt);
    notifications++;
}
static void delayed_call(int ms_delay, void (*fn)(int, void *), void *arg)
{
    assert(ms_delay == 500);
    timer_cb = fn;
    timer_arg = arg;
}
int studio_film_lv_key(struct event *event);
static void fake_simple_button(int k)
{
    assert(k < 0);
    struct event event = {0, k, NULL, -123456};
    assert(!studio_film_lv_key(&event));
}
#endif
uint32_t task_create(const char *n, int a, int b, void (*fn)(void *), void *arg)
{
    if (fail_task)
        return 0;
    if (streq(n, "film_lv"))
    {
        assert(!deferred_fn);
        deferred_fn = fn;
        deferred_arg = arg;
        return 1;
    }
    fn(arg);
    return 1;
}
int calls, pending[4], delay, delivery_ticks = 2;
/* Deliver requests asynchronously. Drop one property to model a partial change. */
void prop_request_change(int cmd, const int *ptr, int size)
{
    assert(!studio_film_powering_off() && !RECORDING && !movie && !half);
    assert(cmd >= 1 && cmd <= 3 && size == 4);
    if (cmd > 1)
        assert(*ptr >= -9 && *ptr <= 9);
    calls++;
    if (cmd != drop)
        pending[cmd] = 1000 + *ptr;
    delay = delivery_ticks;
}
void msleep(int delayms)
{
    ms += delayms;
    if (sched_tick)
        sched_tick();
    if (mode_switch)
        shooting_mode = 0;
    if (--delay > 0)
        return;
    if (pending[1])
    {
        lens_info.raw_picstyle = pending[1] - 1000;
        lens_info.picstyle = get_prop_picstyle_index(lens_info.raw_picstyle);
    }
    if (pending[2])
        lens_info.wbs_ba = pending[2] - 1000;
    if (pending[3])
        lens_info.wbs_gm = pending[3] - 1000;
    memset(pending, 0, sizeof pending);
}

#include "ml_controls.inc"

static struct menu_entry style = {
    .min = 1, .max = 10, .select = picstyle_toggle, .priv = &lens_info.picstyle};
static struct menu_entry *entry_find_by_name(const char *n, const char *e)
{
    assert(streq(n, "Expo") && streq(e, "Picture Style"));
    return &style;
}

#include "film.inc"

static void selectrow(int row)
{
    struct menu_entry *e = &studio_film_menu[row];
    entry_being_updated = e;
    e->select(e->priv, 1);
    entry_being_updated = 0;
}
static void set_initial(int i, int a, int b)
{
    lens_info.picstyle = i;
    lens_info.raw_picstyle = get_prop_picstyle_from_index(i);
    lens_info.wbs_ba = a;
    lens_info.wbs_gm = b;
}
static void draw(int row)
{
    struct menu_entry *e = &studio_film_menu[row];
    char help[MENU_MAX_HELP_LEN], v[MENU_MAX_VALUE_LEN], r[MENU_MAX_RINFO_LEN],
        w[MENU_MAX_WARNING_LEN];
    struct menu_display_info d = {.help = help, .value = v, .rinfo = r, .warning = w};
    e->selected = 1;
    e->update(e, &d);
    assert(streq(help, e->help2));
    e->selected = 0;
}
static void test_live(void);
#ifdef S6_FILM
static void test_s6(void);
#endif
int main(void)
{
    assert(COUNT(studio_film_menu) == 11);
    set_initial(9, -6, 3);
    for (int k = 0; k < 11; k++)
        draw(k);
    selectrow(10);
    assert(!calls);
    studio_film_menu[0].select(studio_film_menu[0].priv, 1);
    assert(!calls);
    int *conditions[] = {&RECORDING,
                         &lens_info.job_state,
                         &sensor_cleaning,
                         &ml_shutdown_requested,
                         &half,
                         &interv,
                         &movie,
                         &fail_task};
    for (int i = 0; i < COUNT(conditions); i++)
    {
        *conditions[i] = 1;
        selectrow(1);
        *conditions[i] = 0;
        assert(!calls && !studio_film_record && !studio_film_busy);
    }
    int *needed[] = {&ready, &shown};
    for (int i = 0; i < COUNT(needed); i++)
    {
        *needed[i] = 0;
        selectrow(1);
        *needed[i] = 1;
        assert(!calls && !studio_film_record);
    }
    firmware_version = "1.1.4";
    selectrow(1);
    assert(!calls);
    firmware_version = "1.1.5";
    shooting_mode = 9;
    selectrow(1);
    assert(!calls);
    shooting_mode = 3;
    camera_model_id = 0;
    selectrow(1);
    assert(!calls);
    camera_model_id = MODEL_EOS_700D;
    studio_film_record = 123456;
    selectrow(2);
    selectrow(10);
    assert(!calls);
    studio_film_record = 0;
    set_initial(8, 10, 0);
    selectrow(2);
    assert(!calls);
    puts("PASS browse, bad model/firmware, guarded modes, no props, task failure, invalid record, "
         "bad shifts");
    for (int i = 1; i <= 10; i++)
        for (int a = -9; a <= 9; a++)
            for (int b = -9; b <= 9; b++)
            {
                set_initial(i, a, b);
                struct studio_film_settings orig = studio_film_read();
                for (int k = 0; k < 10; k++)
                {
                    selectrow(k);
                    assert(studio_film_matches(studio_film_stock[k + 1].settings));
                    assert(streq(studio_film_current(), studio_film_stock[k + 1].name));
                    int record = studio_film_record, verified = studio_film_verified;
                    studio_film_record = 0;
                    studio_film_verified = 0;
                    studio_film_last_row = -1;
                    studio_film_issue = 0;
                    studio_film_record = record;
                    studio_film_verified = verified;
                    assert(streq(studio_film_current(), studio_film_stock[k + 1].name));
                    draw(k);
                }
                selectrow(10);
                assert(studio_film_matches(orig) && !studio_film_record);
            }
    puts("PASS 3610 initial combinations x 10 recipe switches, saved state reload, restore");
    for (drop = 1; drop <= 3; drop++)
    {
        set_initial(10, -3, 2);
        selectrow(0);
        assert(studio_film_issue && streq(studio_film_current(), "Adjusted"));
        int old = drop;
        drop = 0;
        selectrow(10);
        assert(!studio_film_record &&
               studio_film_matches((struct studio_film_settings){10, -3, 2}));
        drop = old;
    }
    drop = 0;
    mode_switch = 1;
    selectrow(2);
    assert(studio_film_issue && streq(studio_film_current(), "Adjusted"));
    mode_switch = 0;
    msleep(100);
    selectrow(10);
    assert(!studio_film_record);
    puts("PASS ignored Picture Style, BA or GM requests, mode change, explicit restore");
    test_live();
#ifdef S6_FILM
    test_s6();
#endif
    return 0;
}

int previewed, accepted, restored, failed;
void studio_film_lv_draw(void)
{
    assert(studio_film_lv_active());
    assert(studio_film_lv_id() >= 0 && studio_film_lv_id() <= 10);
    frames++;
    const char *msg = studio_film_lv_status();
    if (streq(msg, "Preview"))
        previewed++;
    if (streq(msg, "Applied"))
        accepted++;
    if (streq(msg, "Restored"))
        restored++;
    if (streq(msg, "Not confirmed"))
        failed++;
}
static void key(int code, int arg, int expect)
{
    struct event ev = {0, code, NULL, arg};
    int result = studio_film_lv_key(&ev);
    if (result != expect)
        fprintf(stderr, "key %x arg %d expected %d got %d %u ms, down=%d mode=%d active=%d\n", code,
                arg, expect, result, ms, film_set_down, film_lv_action, studio_film_lv_active());
    assert(result == expect);
}
#define PASS(k) key(BGMT_##k, 1, 1)
#define TAKE(k) key(BGMT_##k, 1, 0)
static void drive(void (*callback)(void))
{
    assert(deferred_fn);
    void (*run)(void *) = deferred_fn;
    deferred_fn = NULL;
    sched_tick = callback;
    run(deferred_arg);
    sched_tick = NULL;
    assert(!studio_film_busy && !studio_film_lv_active() && !studio_film_lv_id() && !deferred_fn);
}
static uint32_t started;
static int scenario, stage;
static void begin(int dir, int id)
{
    stage = 0;
    previewed = accepted = restored = failed = 0;
    PASS(PRESS_SET);
    ms += 80;
    key(GMT_OLC_INFO_CHANGED, 1, 1);
    key(GMT_GUICMD_PRESS_BUTTON_SOMETHING, 1, 1);
    if (dir == 2)
        TAKE(WHEEL_RIGHT);
    else if (dir == -2)
        TAKE(WHEEL_LEFT);
    else if (dir > 0)
        TAKE(WHEEL_DOWN);
    else
        TAKE(WHEEL_UP);
    assert(studio_film_lv_id() == id);
    assert(!studio_film_issue);
    started = ms;
}
/* Exercise a duplicated press, release bounce, then an action once the
 * simulated camera has had time to publish the new parameter values. */
static void timeline(void)
{
    unsigned dt = ms - started;
    if (!stage && dt >= 40)
    {
        TAKE(PRESS_SET);
        assert(film_lv_action == FILM_BROWSE);
        PASS(UNPRESS_SET);
        stage++;
    }
    if (stage == 1 && dt >= 65)
    {
        TAKE(PRESS_SET);
        assert(film_lv_action == FILM_BROWSE);
        TAKE(UNPRESS_SET);
        stage++;
    }
    if (stage == 2 && dt >= 260)
    {
        stage++;
        switch (scenario)
        {
        case 1:
            TAKE(PRESS_SET);
            TAKE(UNPRESS_SET);
            break;
        case 2:
            TAKE(TRASH);
            break;
        case 3:
            TAKE(MENU);
            break;
        case 4:
            PASS(LV);
            lv = 0;
            break;
        case 5:
            PASS(PRESS_HALFSHUTTER);
            half = 1;
            break;
        case 6:
            PASS(PRESS_ZOOM_IN);
            lv_dispsize = 5;
            break;
        case 7:
            preshutdown = 1;
            break;
        case 8:
            movie = 1;
            PASS(LV);
            break;
        case 9:
            lv = 0;
            break;
        case 10:
            key(BGMT_WHEEL_DOWN, 12, 0);
            TAKE(WHEEL_UP);
            TAKE(PRESS_SET);
            TAKE(UNPRESS_SET);
            break;
        case 11:
            (void)0;
            break;
        default:
            assert(0);
        }
    }
    if (stage == 3 && dt >= 550 && scenario == 5)
        half = 0;
}

/* MENU arrives after requests leave the worker, before the first reply. */
static void cancel_pending(void)
{
    if (!stage && delay > 0)
    {
        TAKE(MENU);
        stage++;
    }
}

static void test_live(void)
{
    set_initial(4, 0, 0);
    studio_film_record = 117838121;
    studio_film_verified = 0;
    struct studio_film_settings orig;
    assert(studio_film_unpack(studio_film_record, &orig) == 6);
    assert(orig.style == 4 && !orig.ba && !orig.gm);
    assert(!studio_film_current_id() && streq(studio_film_current(), "Adjusted"));
    selectrow(1);
    assert(studio_film_current_id() == 2);
    selectrow(10);
    assert(!studio_film_record && !studio_film_verified && studio_film_matches(orig));
    puts("PASS S2 backup 117838121, correct original Landscape/0/0, no S3 identity confusion");
    shown = 0;
    int oldcalls = calls;
    PASS(PRESS_SET);
    PASS(UNPRESS_SET);
    PASS(WHEEL_DOWN);
    PASS(WHEEL_UP);
    PASS(WHEEL_RIGHT);
    PASS(WHEEL_LEFT);
    PASS(TRASH);
    PASS(MENU);
    PASS(PRESS_SET);
    ms += 9100;
    PASS(WHEEL_DOWN);
    PASS(UNPRESS_SET);
    key(BGMT_PRESS_SET, -123456, 1);
    PASS(WHEEL_UP);
    lv_dispsize = 5;
    PASS(PRESS_SET);
    PASS(WHEEL_DOWN);
    PASS(UNPRESS_SET);
    lv_dispsize = 1;
    studio_film_lv_enabled = 0;
    PASS(PRESS_SET);
    PASS(WHEEL_UP);
    PASS(UNPRESS_SET);
    studio_film_lv_enabled = 1;
    movie = 1;
    PASS(PRESS_SET);
    PASS(WHEEL_UP);
    PASS(UNPRESS_SET);
    movie = 0;
    dialog = 1;
    PASS(PRESS_SET);
    PASS(WHEEL_UP);
    PASS(UNPRESS_SET);
    dialog = 0;
    lv = 0;
    PASS(PRESS_SET);
    PASS(WHEEL_UP);
    PASS(UNPRESS_SET);
    lv = 1;
    ready = 0;
    PASS(PRESS_SET);
    PASS(WHEEL_UP);
    PASS(UNPRESS_SET);
    ready = 1;
    preshutdown = 1;
    PASS(PRESS_SET);
    PASS(WHEEL_UP);
    PASS(UNPRESS_SET);
    preshutdown = 0;
    fail_task = 1;
    PASS(PRESS_SET);
    TAKE(WHEEL_UP);
    PASS(UNPRESS_SET);
    fail_task = 0;
    assert(calls == oldcalls && !studio_film_busy && !deferred_fn);
    puts("PASS normal camera keys, disabled shortcut, lost release, fake events, failed task, "
         "missing props and unsafe states");
    begin(1, 1);
    PASS(UNPRESS_SET);
    TAKE(MENU);
    drive(NULL);
    assert(calls == oldcalls && !studio_film_record);
    begin(-1, 10);
    PASS(UNPRESS_SET);
    TAKE(TRASH);
    drive(NULL);
    assert(calls == oldcalls && !studio_film_record);
    begin(2, 1);
    PASS(UNPRESS_SET);
    TAKE(WHEEL_LEFT);
    assert(studio_film_lv_id() == 10);
    key(BGMT_WHEEL_RIGHT, 3, 0);
    assert(studio_film_lv_id() == 3);
    TAKE(MENU);
    drive(NULL);
    begin(-2, 10);
    PASS(UNPRESS_SET);
    TAKE(TRASH);
    drive(NULL);
    assert(calls == oldcalls && !studio_film_record);
    puts("PASS main dial LEFT/RIGHT and alternate UP/DOWN wheel codes, wrap and batching");
    for (int j = 0; j < 3; j++)
    {
        if (j == 0)
        {
            studio_film_record = 117838121;
            studio_film_verified = 0;
        }
        if (j == 1)
        {
            shown = 1;
            selectrow(7);
            shown = 0;
        }
        if (j == 2)
        {
            shown = 1;
            selectrow(10);
            shown = 0;
        }
        int saved = studio_film_record, verified = studio_film_verified;
        struct studio_film_settings old = studio_film_read();
        int id = studio_film_current_id();
        for (scenario = 2; scenario <= 11; scenario++)
        {
            if (scenario == 7 || scenario == 8 || scenario == 10)
                continue;
            int rr = redraws;
            begin(1, id + 1);
            drive(timeline);
            half = 0;
            lv = 1;
            lv_dispsize = 1;
            if (!studio_film_matches(old) || studio_film_record != saved ||
                studio_film_verified != verified)
                fprintf(stderr, "restore scenario %d, initial backup %d, reason %s\n",
                        scenario, saved, studio_film_issue ? studio_film_issue : "(none)");
            assert(studio_film_matches(old) && studio_film_record == saved &&
                   studio_film_verified == verified);
            assert(redraws == rr + 1 && previewed && !accepted);
        }
    }
    puts("PASS cancel on MENU, trash, zoom, half-shutter, idle timeout, LV key or LV loss with or "
         "without an earlier S2 or S3 backup");
    for (scenario = 7; scenario <= 8; scenario++)
    {
        set_initial(10, -8, 7);
        struct studio_film_settings old = studio_film_read();
        begin(1, 1);
        drive(timeline);
        assert(studio_film_record && !studio_film_verified && !accepted && studio_film_issue);
        preshutdown = movie = 0;
        shown = 1;
        selectrow(10);
        shown = 0;
        assert(!studio_film_record && !studio_film_verified && studio_film_matches(old));
    }
    puts("PASS shutdown and movie prevent unsafe writes, retain manual recovery");
    for (drop = 1; drop <= 3; drop++)
    {
        set_initial(10, -8, 7);
        struct studio_film_settings old = studio_film_read();
        begin(1, 1);
        PASS(UNPRESS_SET);
        drive(NULL);
        assert(!accepted && !studio_film_record && !studio_film_verified &&
               studio_film_matches(old) && failed);
    }
    drop = 0;
    puts("PASS silently ignored individual setting, rollback, no false positive");
    delivery_ticks = 14;
    begin(1, 1);
    PASS(UNPRESS_SET);
    drive(cancel_pending);
    assert(stage && delay <= 0 && !accepted && restored && !studio_film_record &&
           studio_film_matches((struct studio_film_settings){10, -8, 7}));
    delivery_ticks = 2;
    puts("PASS delayed camera notifications during cancellation");
    set_initial(9, -4, -6);
    struct studio_film_settings initial = studio_film_read();
    /* Force a 32-bit millisecond rollover during the first preview. */
    ms = UINT32_MAX - 155u;
    for (int n = 1; n <= 20; n++)
    {
        int id = (n - 1) % 10 + 1;
        scenario = 1;
        begin(n <= 10 ? 2 : 1, id);
        drive(timeline);
        assert(studio_film_current_id() == id && previewed && accepted == 1 && !failed);
        assert(studio_film_matches(studio_film_stock[id].settings));
    }
    scenario = 10;
    oldcalls = calls;
    begin(1, 1);
    drive(timeline);
    assert(studio_film_current_id() == 2 && accepted == 1 && !failed && calls - oldcalls <= 6);
    shown = 1;
    selectrow(10);
    shown = 0;
    assert(!studio_film_record && !studio_film_verified && studio_film_matches(initial));
    puts("PASS full wheel rotation, initial release, bounce, SET, immediate confirm with rapid "
         "batched rotation, existing restore snapshot");
}

#ifdef S6_FILM
enum { HOLD_ONLY, HOLD_DOWN, PLAY_UP, PLAY_RESTORE };
static int flow, baseline_calls;

static void fire_timer(void)
{
    assert(timer_cb);
    ms += 500;
    timer_cb(0, timer_arg);
}

static void preview_schedule(void)
{
    unsigned elapsed = ms - started;
    if (!stage)
    {
        assert(calls == baseline_calls);
        if (elapsed < 180)
            return;
        not_ready = 0;
        stage++;
    }
    if (stage == 1 && elapsed >= 425)
    {
        assert(studio_preview_ready() && studio_film_lv_active());
        if (flow == HOLD_ONLY || flow == HOLD_DOWN)
        {
            assert(!studio_film_lv_id() && calls == baseline_calls);
            assert(streq(studio_film_lv_status(), "Choose film"));
            if (flow == HOLD_ONLY)
            {
                TAKE(PRESS_SET);
                TAKE(UNPRESS_SET);
            }
            else
            {
                TAKE(PRESS_DOWN);
                TAKE(PRESS_DOWN);
                TAKE(UNPRESS_DOWN);
                assert(studio_film_lv_id() == 1);
            }
        }
        else
        {
            assert(studio_film_lv_id() == 4 && studio_film_matches(studio_film_stock[4].settings));
            TAKE(PRESS_UP);
            TAKE(UNPRESS_UP);
            assert(studio_film_lv_id() == 3);
        }
        stage++;
    }
    if (stage == 2 && elapsed >= 825)
    {
        if (flow == PLAY_UP)
        {
            TAKE(PRESS_SET);
            TAKE(UNPRESS_SET);
        }
        else TAKE(MENU);
        stage++;
    }
}

static void test_s6(void)
{
    shooting_mode = SHOOTMODE_AV;
    set_initial(10, -2, 1);
    struct studio_film_settings before = studio_film_read();
    baseline_calls = calls;
    PASS(PRESS_SET);
    PASS(UNPRESS_SET);
    fire_timer();
    PASS(WHEEL_RIGHT);
    PASS(PRESS_UP);
    PASS(UNPRESS_UP);
    assert(!deferred_fn && calls == baseline_calls);
    PASS(PRESS_SET);
    PASS(UNPRESS_SET);
    void *stale = timer_arg;
    ms += 30;
    PASS(PRESS_SET);
    timer_cb(0, stale);
    assert(!deferred_fn);
    PASS(UNPRESS_SET);
    for (flow = HOLD_ONLY; flow <= PLAY_RESTORE; flow++)
    {
        baseline_calls = calls;
        stage = 0;
        not_ready = 1;
        if (flow == HOLD_ONLY || flow == HOLD_DOWN)
        {
            PASS(PRESS_SET);
            key(0x56, 1, 1);
            fire_timer();
            PASS(UNPRESS_SET);
        }
        else
        {
            studio_film_lv_enabled = 0;
            shown = 1;
            assert(studio_film_lv_from_menu(&studio_film_menu[3]));
        }
        assert(preview_open && shown && deferred_fn);
        started = ms;
        drive(preview_schedule);
        assert(!shown && !preview_open && !studio_film_issue);
        if (flow == HOLD_ONLY)
            assert(calls == baseline_calls && !studio_film_record);
        if (flow == HOLD_DOWN)
            assert(calls > baseline_calls && studio_film_matches(before) && !studio_film_record);
        if (flow == PLAY_UP || flow == PLAY_RESTORE)
            assert(studio_film_current_id() == 3 && studio_film_matches(studio_film_stock[3].settings));
    }
    shown = 1;
    selectrow(10);
    assert(!studio_film_record && studio_film_matches(before));
    puts("PASS S6 Av short SET, stale timer, hold without writes, arrow-only selection, "
         "PLAY, dial shortcut disabled, rollback and confirmed stock");
    baseline_calls = calls;
    assert(studio_film_lv_from_menu(&studio_film_menu[10]) && studio_film_issue && !deferred_fn);
    lv_dispsize = 5;
    assert(studio_film_lv_from_menu(&studio_film_menu[0]) && studio_film_issue && !deferred_fn);
    lv_dispsize = 1;
    block_entry = 1;
    assert(studio_film_lv_from_menu(&studio_film_menu[0]) && studio_film_issue && !deferred_fn);
    block_entry = 0;
    not_ready = 1;
    assert(studio_film_lv_from_menu(&studio_film_menu[0]) && deferred_fn);
    drive(NULL);
    not_ready = 0;
    assert(!preview_open && !studio_film_record && calls == baseline_calls && notifications);
    puts("PASS S6 invalid PLAY selection, zoom, transparent dialog failure, timeout without writes");
}
#endif
