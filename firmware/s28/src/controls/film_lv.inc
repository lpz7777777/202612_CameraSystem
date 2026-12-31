/* SPDX-License-Identifier: GPL-2.0-or-later
 * One worker owns all Picture Style and WB writes. The GUI thread only
 * publishes a requested stock and a final choice, never sleeps or draws.
 * The original SET pair continues down the Canon path. Only a new SET
 * press *after* the initial release may accept the preview. */
extern void studio_film_lv_draw(void);

enum { FILM_BROWSE, FILM_ACCEPT, FILM_CANCEL, FILM_FINISH };
static volatile int film_lv_action, film_lv_requested;
static volatile int film_lv_chosen;
static volatile int studio_lv_applied;
static CONFIG_INT("studio.film.color",studio_lv_color,1);
static CONFIG_INT("studio.lv.delay",studio_lv_hold,1);
static CONFIG_INT("studio.lv.hud",studio_lv_ui,1);
#define ST_LV_PREFS \
    { .name="Film SET delay", .priv=&studio_lv_hold, .max=3, .icon_type=IT_DICE, \
      .choices=(const char *[]){"0.32 s","0.50 s","0.85 s","SET + dial"}, \
      .help="In photo LV, use SET with the dial at any delay." }, \
    { .name="Film finder", .priv=&studio_lv_ui, .max=1, .icon_type=IT_DICE, \
      .choices=(const char *[]){"Compact strip","Exposure and film"}, \
      .help="While choosing, hold LEFT for base color. RIGHT hides the strip." },

static volatile unsigned film_lv_base, film_lv_hide;
static volatile unsigned film_lv_hud_change;
static unsigned film_lv_hold_ms(void)
{
    return studio_lv_hold==3 ? 0 : studio_lv_hold==2 ? 850 : studio_lv_hold==0 ? 320 : 500;
}
int studio_lv_dialog(void)
{
    int mode=studio_lv_color;
    if (mode!=1 && mode!=2) return 0;
    if (studio_film_busy==FILM_LIVE)
        return !film_lv_base && film_lv_action==FILM_BROWSE &&
               (!film_lv_chosen || studio_lv_applied==film_lv_requested) &&
               studio_preview_ready();
    return mode==2 && !studio_film_busy && !gui_menu_shown() &&
           gui_state==GUISTATE_IDLE && CURRENT_GUI_MODE<=3;
}
int studio_lv_stock(void)
{
    if (!studio_lv_dialog() || studio_film_blocked()) return 0;
    if (studio_film_busy==FILM_LIVE && film_lv_chosen)
    {
        int id=studio_lv_applied;
        return id>0 && id<COUNT(studio_film_stock) && id==film_lv_requested &&
               studio_film_matches(studio_film_target(id)) ? id : 0;
    }
    return studio_film_current_id();
}
static volatile uint32_t film_lv_turn;
static const char *volatile film_lv_message;
static int film_lv_mode, film_lv_menu;
static int film_set_mode, film_set_consumed, film_nav_held;
static volatile int film_set_down;
static volatile uint32_t film_set_time;
static uint32_t film_release_time;

/* ML-only event. Never deliver a simulated physical SET to Canon.
 * Timer callbacks must not sleep, enter a dialog, draw, or change props. */
#define MLEV_STUDIO_FILM_HOLD (-20)
static void film_lv_hold_timer(int timer, void *token)
{
    (void)timer;
    if (film_set_down == 1 && (uint32_t)(uintptr_t)token == film_set_time)
        fake_simple_button(MLEV_STUDIO_FILM_HOLD);
}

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
    return LV_NON_PAUSED && lv_dispsize == 1 && DISPLAY_IS_ON &&
           !studio_film_blocked() && studio_preview_ready();
}

static int film_lv_allowed(void)
{
    return film_lv_action < FILM_CANCEL && film_lv_mode == shooting_mode && film_lv_idle();
}

/* Button ownership is distinct from permission to write. SET can move the
 * focus frame and briefly change Canon's topmost LV dialog. Require normal
 * shooting context to arm, then wait for the dedicated transparent ML
 * dialog. Never write during transition or on an unrelated Canon dialog. */
static int film_lv_armable(void)
{
    return studio_film_lv_enabled && !studio_film_busy && !gui_menu_shown() &&
           LV_NON_PAUSED && lv_dispsize == 1 && DISPLAY_IS_ON &&
           gui_state == GUISTATE_IDLE && CURRENT_GUI_MODE <= 3 && !studio_film_blocked();
}

static int film_lv_acquire(int ticks)
{
    int stable = 0;
    for (int i = 0; i < ticks; i++)
    {
        if (film_lv_action >= FILM_CANCEL || shooting_mode != film_lv_mode ||
            studio_film_powering_off() || is_movie_mode() || RECORDING ||
            get_halfshutter_pressed() || sensor_cleaning || is_intervalometer_running())
            return 0;
        if (!LV_NON_PAUSED || lv_dispsize != 1) return 0;
        stable = film_lv_idle() ? stable + 1 : 0;
        if (stable >= 2) return 1;
        msleep(25);
    }
    return 0;
}

static int film_lv_restore_allowed(void)
{
    /* LV may have just closed. Never restart it or write in a Canon dialog. */
    return !lv_paused && (studio_preview_ready() || (!gui_menu_shown() && display_idle()));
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
    int left = 0;
    /* The initial snapshot is taken only after the transparent dialog has
     * become ready. A stopped or unavailable LV never starts a write. */
    if (!film_lv_acquire(60))
    {
        if (film_lv_action < FILM_CANCEL && !studio_film_powering_off() &&
            lv && !is_movie_mode() && !RECORDING && !get_halfshutter_pressed())
        {
            studio_film_issue = "LV preview unavailable.";
            if (DISPLAY_IS_ON) NotifyBox(1800, "%s", studio_film_issue);
        }
        goto done;
    }
    struct studio_film_settings before = studio_film_read();
    struct studio_film_settings original = before;
    int saved = studio_film_record;
    int verified = studio_film_verified;
    int applied = 0, changed = 0, failed = 0;
    uint32_t frame = get_ms_clock() - 350u;
    unsigned drawn=0;
    if (!film_lv_allowed() || !studio_film_valid(before) || !studio_film_matches(before) ||
        (saved && studio_film_unpack(saved, &original) < 0)) goto done;

    while (film_lv_action < FILM_CANCEL)
    {
        /* A transient AF overlay must not release the dial to Av. The next
         * request still needs a verified, unobstructed LV display. */
        if (!film_lv_allowed() && !film_lv_acquire(16)) break;
        /* The UI may preempt us. Take the event timestamp before "now"
         * so an incoming click cannot look like 49 days of inactivity. */
        const uint32_t turn = film_lv_turn;
        const int id = film_lv_requested;
        const uint32_t now = get_ms_clock();
        if (turn != film_lv_turn) continue;
        if (!film_lv_menu && now - turn >= 30000u) break;
        /* Present turns and comparison immediately but leave unchanged
         * panels alone for most frames. Never render in the event path. */
        unsigned change=film_lv_hud_change;
        int draw=(change!=drawn || now-frame>=350u);
        if (draw) {drawn=change;frame=now;}
        if (!film_lv_chosen || !id)
        {
            /* SET held without a dial click only arms the strip. This
             * includes a camera with no current recipe or a manual tweak. */
            if (film_lv_action == FILM_ACCEPT) goto done;
            if (draw) film_lv_draw("Choose film");
            msleep(20);
            continue;
        }
        if (draw) film_lv_draw(id == applied ? "Preview" : "Checking");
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
            if (!studio_film_apply(studio_film_target(id), style, film_lv_allowed))
            {
                failed = film_lv_allowed();
                break;
            }
            studio_lv_applied = applied = id;
            frame = get_ms_clock() - 350u;
            continue;
        }
        if (!studio_film_matches(studio_film_target(id)))
        {
            failed = 1;
            break;
        }
        if (film_lv_action == FILM_ACCEPT && id == film_lv_requested && film_lv_allowed())
        {
            film_lv_action = FILM_FINISH;
            studio_film_save(studio_film_pack(original, 0), studio_film_pack(original, id));
            remember_stock(id);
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
        /* If LV itself has closed, the owner must release the transparent
         * dialog before display_idle() can report a safe photo screen. */
        if (!LV_NON_PAUSED)
        {
            studio_preview_leave();
            left = 1;
        }
        if (film_lv_restore(before, style))
            studio_film_save(saved, verified);
        else
        {
            studio_film_issue = "Preview ended. Check settings or restore original.";
            failed = 1;
        }
    }
    film_lv_action = FILM_FINISH;
    if (changed && film_lv_idle())
    {
        film_lv_draw(failed ? "Not confirmed" : "Restored");
        msleep(failed ? 800 : 200);
    }

done:
    film_lv_action = FILM_FINISH;
    film_lv_base = film_lv_hide = 0;
    if (!left) studio_preview_leave();
    studio_film_busy = FILM_IDLE;
}

static void film_lv_turn_dial(const struct event *event, int current)
{
    const int total = COUNT(studio_film_stock) - 1;
    const int arrow = event->param == BGMT_PRESS_UP || event->param == BGMT_PRESS_DOWN;
    const int dir = (event->param == BGMT_WHEEL_RIGHT || event->param == BGMT_WHEEL_DOWN ||
                     event->param == BGMT_PRESS_DOWN)
                  ? 1 : -1;
    /* Canon may combine several clicks in one event. */
    const int steps = !arrow && event->arg > 1 && event->arg <= 255 ? event->arg : 1;
    if (!current) current = dir > 0 ? total : 1;
    film_lv_turn = get_ms_clock();
    film_lv_hide=0;
    film_lv_requested = MOD(current - 1 + dir * steps, total) + 1;
    film_lv_message = "Checking";
    film_lv_chosen = 1;
    ++film_lv_hud_change;
}

static int film_lv_begin(const struct event *event, int id, int from_menu)
{
    struct studio_film_settings original;
    if (studio_film_busy || id < from_menu || id >= COUNT(studio_film_stock)) return 0;
    if (studio_film_record && studio_film_unpack(studio_film_record, &original) < 0)
    {
        studio_film_issue = "Invalid backup. Check settings manually.";
        return 0;
    }
    struct menu_entry *style = studio_film_style_control();
    if (!style)
    {
        studio_film_issue = "Picture Style control not available.";
        return 0;
    }

    studio_film_last_row = -1;
    studio_film_issue = 0;
    film_lv_mode = shooting_mode;
    studio_lv_applied=0;
    film_lv_action = FILM_BROWSE;
    film_lv_menu = from_menu;
    film_nav_held = 0;
    film_lv_hide=film_lv_base=0;
    if (event)
        film_lv_turn_dial(event, studio_film_current_id());
    else
    {
        if (from_menu) film_set_down = film_set_consumed = 0;
        film_lv_requested = id;
        film_lv_chosen = from_menu;
        film_lv_turn = get_ms_clock();
        film_lv_message = from_menu ? "Checking" : "Choose film";
    }
    studio_film_busy = FILM_LIVE;
    if (!studio_preview_enter())
    {
        studio_film_issue = "LV preview unavailable.";
        studio_film_busy = FILM_IDLE;
        return 0;
    }
    uint32_t task = task_create("film_lv", 0x1c, 0x3000, film_lv_task, style);
    if (!task || task == (uint32_t)-1)
    {
        studio_film_issue = "Camera busy. Release shutter and wait.";
        studio_preview_leave();
        studio_film_busy = FILM_IDLE;
        return 0;
    }
    return 1;
}

static int film_lv_other_control(int key)
{
    return key == BGMT_PRESS_HALFSHUTTER || key == BGMT_LV ||
           key == BGMT_PRESS_ZOOM_IN || key == BGMT_PRESS_ZOOM_OUT ||
           key == BGMT_PLAY || key == BGMT_Q || key == BGMT_INFO ||
           key == BGMT_PRESS_LEFT || key == BGMT_PRESS_RIGHT ||
           key == BGMT_TOUCH_1_FINGER || key == BGMT_TOUCH_2_FINGER;
}

int studio_film_lv_key(struct event *event)
{
    if (event->type != 0) return 1;
    const int key = event->param;
    const uint32_t now = get_ms_clock();
    if (key == MLEV_STUDIO_FILM_HOLD)
    {
        unsigned delay=film_lv_hold_ms();
        if (IS_FAKE(event) && film_set_down == 1 && delay && now - film_set_time + 20u >= delay &&
            now - film_set_time < 8000u && film_set_mode == shooting_mode && film_lv_armable())
        {
            film_set_down = 2;
            film_lv_begin(NULL, studio_film_current_id(), 0);
        }
        return 0;
    }
    if (IS_FAKE(event)) return 1;
    /* Canon may emit an extra button notification between SET and a dial
     * click. It is neither a key release nor an interruption. */
    if (key < 0 || key == GMT_OLC_INFO_CHANGED || key == GMT_GUICMD_PRESS_BUTTON_SOMETHING)
        return 1;
    const int wheel = key == BGMT_WHEEL_LEFT || key == BGMT_WHEEL_RIGHT ||
                      key == BGMT_WHEEL_UP || key == BGMT_WHEEL_DOWN;
    const int arrow = key == BGMT_PRESS_UP ? 1 : key == BGMT_PRESS_DOWN ? 2 : 0;
    const int released = key == BGMT_UNPRESS_UP ? 1 : key == BGMT_UNPRESS_DOWN ? 2 :
                         key == BGMT_UNPRESS_LEFT ? 4 : key == BGMT_UNPRESS_RIGHT ? 8 : 0;
    if (released && (film_nav_held & released))
    {
        film_nav_held &= ~released;
        if (released==4) {film_lv_base=0;++film_lv_hud_change;}
        return 0;
    }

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
            /* Observe before optional ML bindings, but never consume this
             * first press. Canon still receives the matching SET release. */
            film_set_down = film_lv_armable();
            film_set_consumed = 0;
            film_set_mode = shooting_mode;
            film_set_time = now;
            unsigned delay=film_lv_hold_ms();
            if (film_set_down && delay)
                delayed_call(delay, film_lv_hold_timer, (void *)(uintptr_t)now);
        }
        else if ((wheel || arrow) && film_set_down == 1)
        {
            if (now - film_set_time < 8000u && film_set_mode == shooting_mode &&
                studio_film_lv_enabled && !studio_film_busy && !gui_menu_shown() &&
                LV_NON_PAUSED && lv_dispsize == 1 && !is_movie_mode() &&
                !RECORDING && !studio_film_powering_off() && !get_halfshutter_pressed())
            {
                /* Reserve the first click even if SET caused a temporary
                 * focus dialog. It must not also adjust aperture or shutter. */
                film_set_down = 2;
                if (film_lv_begin(event, 0, 0)) film_nav_held = arrow;
                return 0;
            }
            film_set_down = 0;
        }
        else if (key == BGMT_MENU || key == BGMT_TRASH || film_lv_other_control(key))
            film_set_down = 0;
        /* Ignore unrelated Canon status and AF notifications during a hold. */
        return 1;
    }

    /* LEFT only suppresses our LCD filter. Neither comparison nor a
     * clear screen makes Picture Style, White Balance or exposure writes.
     * Do not treat a held button's repeat events as new toggles. */
    if (key==BGMT_PRESS_LEFT || key==BGMT_PRESS_RIGHT)
    {
        int bit=key==BGMT_PRESS_LEFT ? 4 : 8;
        if (!(film_nav_held&bit) && film_lv_action==FILM_BROWSE)
        {
            if (bit==4) film_lv_base=1;
            else film_lv_hide=!film_lv_hide;
            film_lv_turn=now;
            ++film_lv_hud_change;
        }
        film_nav_held |= bit;
        return 0;
    }
    if (!LV_NON_PAUSED || is_movie_mode() || RECORDING || studio_film_powering_off() ||
        film_lv_mode != shooting_mode || film_lv_other_control(key))
    {
        if (film_lv_action < FILM_CANCEL) film_lv_action = FILM_CANCEL;
        return 1;
    }
    /* Even during the brief transition to the transparent dialog, never leak a click
     * through to exposure or let a second key trigger another menu action. */
    if (key == BGMT_MENU || key == BGMT_TRASH)
    {
        if (film_lv_action < FILM_CANCEL) film_lv_action = FILM_CANCEL;
        return 0;
    }
    if (wheel || arrow)
    {
        if (film_lv_action == FILM_BROWSE && !(film_nav_held & arrow))
            film_lv_turn_dial(event, film_lv_requested);
        film_nav_held |= arrow;
        return 0;
    }
    if (key == BGMT_PRESS_SET)
    {
        if (!film_set_down && !film_set_consumed)
        {
            film_set_consumed = 1;
            if (film_lv_action == FILM_BROWSE && studio_preview_ready() &&
                now - film_release_time >= 55u)
                film_lv_action = FILM_ACCEPT;
        }
        return 0;
    }
    return 1;
}
