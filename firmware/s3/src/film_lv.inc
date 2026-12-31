/* SPDX-License-Identifier: GPL-2.0-or-later
 * One worker owns all Picture Style and WB writes. The GUI thread only
 * publishes a requested stock and a final choice, never sleeps or draws.
 * The original SET pair continues down the Canon path. Only a new SET
 * press *after* the initial release may accept the preview. */
extern void studio_film_lv_draw(void);

enum { FILM_BROWSE, FILM_ACCEPT, FILM_CANCEL, FILM_FINISH };
static volatile int film_lv_action, film_lv_requested;
static volatile uint32_t film_lv_turn;
static const char *volatile film_lv_message;
static int film_lv_mode;
static int film_set_down, film_set_consumed;
static uint32_t film_set_time, film_release_time;

int studio_film_lv_active(void)
{
    return studio_film_busy == FILM_LIVE;
}

int studio_film_lv_id(void)
{
    return studio_film_lv_active() ? film_lv_requested : 0;
}

const char *studio_film_lv_status(void)
{
    return film_lv_message ? film_lv_message : "Checking";
}

static int film_lv_idle(void)
{
    return studio_film_lv_enabled && LV_NON_PAUSED && lv_dispsize == 1 &&
           !gui_menu_shown() && !studio_film_blocked() && liveview_display_idle();
}

static int film_lv_allowed(void)
{
    return film_lv_action < FILM_CANCEL && film_lv_mode == shooting_mode && film_lv_idle();
}

static int film_lv_restore_allowed(void)
{
    /* LV may have just closed. Never restart it or write in a Canon dialog. */
    return !lv_paused && !gui_menu_shown() && display_idle();
}

static void film_lv_draw(const char *message)
{
    film_lv_message = message;
    if (film_lv_idle()) studio_film_lv_draw();
}

static int film_lv_restore(struct studio_film_settings before, struct menu_entry *style)
{
    /* Give any outstanding notification and LV transition time to settle.
     * Wait for two safe readings. If the shutter stays held, leave the user
     * in control, with the permanent restore record still available. */
    int stable = 0;
    for (int i = 0; i < 100; i++)
    {
        if (studio_film_powering_off() || RECORDING || is_movie_mode()) return 0;
        msleep(25);
        if (i < 5) continue;
        stable = !studio_film_blocked() && film_lv_restore_allowed() ? stable + 1 : 0;
        if (stable == 2)
            return studio_film_apply(before, style, film_lv_restore_allowed);
    }
    return 0;
}

static void film_lv_task(void *arg)
{
    struct menu_entry *style = arg;
    struct studio_film_settings before = studio_film_read();
    struct studio_film_settings original = before;
    int saved = studio_film_record;
    int verified = studio_film_verified;
    int applied = 0, changed = 0, failed = 0;
    uint32_t frame = get_ms_clock() - 100u;
    if (!film_lv_allowed() || !studio_film_valid(before) || !studio_film_matches(before) ||
        (saved && studio_film_unpack(saved, &original) < 0)) goto done;

    while (film_lv_allowed())
    {
        /* The UI may preempt us. Take the event timestamp before "now"
         * so an incoming click cannot look like 49 days of inactivity. */
        const uint32_t turn = film_lv_turn;
        const int id = film_lv_requested;
        const uint32_t now = get_ms_clock();
        if (turn != film_lv_turn) continue;
        if (now - turn >= 30000u) break;
        if (now - frame >= 100u)
        {
            film_lv_draw(id == applied ? "Preview" : "Checking");
            frame = now;
        }
        if (id != applied)
        {
            /* A fast spin is one target. A slow turn previews each stop.
             * SET flushes any pending turn instead of accepting the old ID. */
            if (id != film_lv_requested || (film_lv_action == FILM_BROWSE && now - turn < 85u))
            {
                msleep(20);
                continue;
            }
            if (!changed)
            {
                if (!studio_film_matches(before)) { failed = 1; break; }
                studio_film_save(studio_film_pack(original, 0), 0);
                changed = 1;
            }
            if (!studio_film_apply(studio_film_stock[id].settings, style, film_lv_allowed))
            {
                failed = film_lv_allowed();
                break;
            }
            applied = id;
            frame = get_ms_clock() - 100u;
            continue;
        }
        if (!studio_film_matches(studio_film_stock[id].settings))
        {
            failed = 1;
            break;
        }
        if (film_lv_action == FILM_ACCEPT && id == film_lv_requested && film_lv_allowed())
        {
            film_lv_action = FILM_FINISH;
            studio_film_save(studio_film_pack(original, 0), studio_film_pack(original, id));
            film_lv_draw("Applied");
            msleep(200);
            goto done;
        }
        msleep(20);
    }

    film_lv_action = FILM_CANCEL;
    if (changed)
    {
        film_lv_draw("Restoring");
        if (film_lv_restore(before, style))
            studio_film_save(saved, verified);
        else
        {
            studio_film_issue = "Preview ended. Check settings or restore original.";
            failed = 1;
        }
    }
    film_lv_action = FILM_FINISH;
    if (film_lv_idle())
    {
        film_lv_draw(failed ? "Not confirmed" : "Restored");
        msleep(failed ? 800 : 200);
    }

done:
    film_lv_action = FILM_FINISH;
    if (!studio_film_powering_off() && !gui_menu_shown()) redraw();
    studio_film_busy = FILM_IDLE;
}

static void film_lv_turn_dial(const struct event *event, int current)
{
    const int total = COUNT(studio_film_stock) - 1;
    const int dir = (event->param == BGMT_WHEEL_RIGHT || event->param == BGMT_WHEEL_DOWN)
                  ? 1 : -1;
    /* Canon may combine several clicks in one event. */
    const int steps = event->arg > 1 && event->arg <= 255 ? event->arg : 1;
    if (!current) current = dir > 0 ? total : 1;
    film_lv_turn = get_ms_clock();
    film_lv_requested = MOD(current - 1 + dir * steps, total) + 1;
    film_lv_message = "Checking";
}

static void film_lv_begin(struct event *event)
{
    struct studio_film_settings original;
    if (studio_film_record && studio_film_unpack(studio_film_record, &original) < 0)
    {
        studio_film_issue = "Invalid backup. Check settings manually.";
        return;
    }
    struct menu_entry *style = studio_film_style_control();
    if (!style)
    {
        studio_film_issue = "Picture Style control not available.";
        return;
    }

    studio_film_last_row = -1;
    studio_film_issue = 0;
    film_lv_mode = shooting_mode;
    film_lv_action = FILM_BROWSE;
    film_lv_turn_dial(event, studio_film_current_id());
    studio_film_busy = FILM_LIVE;
    uint32_t task = task_create("film_lv", 0x1c, 0x3000, film_lv_task, style);
    if (!task || task == (uint32_t)-1)
    {
        studio_film_issue = "Camera busy. Release shutter and wait.";
        studio_film_busy = FILM_IDLE;
    }
}

int studio_film_lv_key(struct event *event)
{
    if (event->type != 0 || IS_FAKE(event)) return 1;
    const int key = event->param;
    /* Canon may emit an extra button notification between SET and a dial
     * click. It is neither a key release nor an interruption. */
    if (key < 0 || key == GMT_OLC_INFO_CHANGED || key == GMT_GUICMD_PRESS_BUTTON_SOMETHING)
        return 1;
    const int wheel = key == BGMT_WHEEL_LEFT || key == BGMT_WHEEL_RIGHT ||
                      key == BGMT_WHEEL_UP || key == BGMT_WHEEL_DOWN;
    const uint32_t now = get_ms_clock();

    if (key == BGMT_UNPRESS_SET)
    {
        int consumed = film_set_consumed;
        film_set_consumed = 0;
        film_set_down = 0;
        film_release_time = now;
        return !consumed;
    }

    if (!studio_film_lv_active())
    {
        if (key == BGMT_PRESS_SET)
        {
            /* This hook runs after ML's normal SET bindings when inactive. */
            film_set_down = !studio_film_busy && film_lv_idle();
            film_set_consumed = 0;
            film_set_time = now;
        }
        else if (wheel && film_set_down == 1)
        {
            if (now - film_set_time < 2500u && !studio_film_busy && film_lv_idle())
            {
                /* Do not re-arm this press if the worker stops before release. */
                film_set_down = 2;
                film_lv_begin(event);
                return 0;
            }
            film_set_down = 0;
        }
        else film_set_down = 0;
        return 1;
    }

    /* Release ordinary camera controls immediately on exit, including
     * shutter, zoom, live view / record, playback and the touch screen. */
    if (!film_lv_idle() || key == BGMT_PRESS_HALFSHUTTER || key == BGMT_LV ||
        key == BGMT_PRESS_ZOOM_IN || key == BGMT_PRESS_ZOOM_OUT ||
        key == BGMT_PLAY || key == BGMT_Q || key == BGMT_INFO ||
        key == BGMT_TOUCH_1_FINGER || key == BGMT_TOUCH_2_FINGER)
    {
        if (film_lv_action < FILM_CANCEL) film_lv_action = FILM_CANCEL;
        return 1;
    }
    if (key == BGMT_MENU || key == BGMT_TRASH)
    {
        if (film_lv_action < FILM_CANCEL) film_lv_action = FILM_CANCEL;
        return 0;
    }
    if (wheel)
    {
        if (film_lv_action == FILM_BROWSE) film_lv_turn_dial(event, film_lv_requested);
        return 0;
    }
    if (key == BGMT_PRESS_SET)
    {
        if (!film_set_down && !film_set_consumed)
        {
            film_set_consumed = 1;
            if (film_lv_action == FILM_BROWSE && now - film_release_time >= 55u)
                film_lv_action = FILM_ACCEPT;
        }
        return 0;
    }
    return 1;
}
