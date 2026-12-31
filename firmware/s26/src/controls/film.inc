/* SPDX-License-Identifier: GPL-2.0-or-later
 * 700D studio film recipes. Included by menu.c after entry_find_by_name's
 * declaration. Keep Canon's Picture Style definitions and WB mode untouched.
 * The only writers are Expo's Picture Style callback and ML's WB shift API.
 */
#include "picstyle.h"
#include "shoot.h"
#include "notify_box.h"
#include "studio_runtime.h"

#if !defined(CONFIG_700D_115) || !defined(FEATURE_PICSTYLE) || !defined(FEATURE_WHITE_BALANCE) || NUM_PICSTYLES != 10
#error Studio film requires the 700D.115 picture style and white balance implementation.
#endif

/* Checks ML's cached lengths before calling setters that need these properties.
 * A missing initial notification must never be mistaken for a valid zero. */
extern int studio_film_props_ready(void);
extern int studio_film_powering_off(void);
extern int config_autosave;

struct studio_film_settings
{
    int style;  /* 1 Auto, 2–7 built-ins, 8–10 user-defined. */
    int ba;     /* Positive = amber. */
    int gm;     /* Positive = green. */
};

#include "film_stock.inc"

#define STUDIO_FILM_DATA(id, title, style, ba, gm, desc) [id] = { title, { style, ba, gm } },
static const struct
{
    const char *name;
    struct studio_film_settings settings;
} studio_film_stock[] = {
    [0] = { "Original", { 0, 0, 0 } },
    STUDIO_FILM_LIST(STUDIO_FILM_DATA)
};
#undef STUDIO_FILM_DATA

#include "slots.inc"

/* Keep the S2 restore record readable across upgrades and downgrades.
 * v1 has an original triple and a legacy ID. S3 writes legacy ID 0 (adjusted)
 * and verifies the new stock against a separate key with that same original.
 * No implicit application on load, even if the two keys are inconsistent. */
static CONFIG_INT("studio.film.v1", studio_film_record, 0);
static CONFIG_INT("studio.film.s3", studio_film_verified, 0);
static CONFIG_INT("studio.film.lv", studio_film_lv_enabled, 1);
enum { FILM_IDLE, FILM_MENU, FILM_LIVE };
static volatile int studio_film_busy;
static volatile int studio_film_waiting;
static int studio_film_last_row = -1;
static const char *studio_film_issue;

int studio_film_applying(void)
{
    return studio_film_busy != FILM_IDLE;
}

/* Called from the ML property dispatcher after the handlers refresh
 * lens_info. Only film_apply or film_lv can own the shared wait channel.
 * A stale or coalesced signal cannot substitute for actual read-back. */
void studio_film_notify(unsigned property)
{
    if (studio_film_waiting && (property == PROP_PICTURE_STYLE ||
        property == PROP_WBS_BA || property == PROP_WBS_GM))
        studio_event_signal(ST_CH_FILM_APPLY);
}

static struct studio_film_settings studio_film_read(void)
{
    return (struct studio_film_settings) {
        lens_info.picstyle, lens_info.wbs_ba, lens_info.wbs_gm
    };
}

static int studio_film_valid(struct studio_film_settings s)
{
    return s.style >= 1 && s.style <= NUM_PICSTYLES &&
           s.ba >= -9 && s.ba <= 9 && s.gm >= -9 && s.gm <= 9;
}

static int studio_film_pack(struct studio_film_settings s, int id)
{
    return 0x07000000 | (id << 16) | (s.style << 10) |
           ((s.ba + 9) << 5) | (s.gm + 9);
}

static int studio_film_unpack(int saved, struct studio_film_settings *s)
{
    unsigned bits = (unsigned) saved;
    int id = (bits >> 16) & 255;
    s->style = (bits >> 10) & 15;
    s->ba = (int)((bits >> 5) & 31) - 9;
    s->gm = (int)(bits & 31) - 9;
    if (!studio_film_valid(*s) || id >= COUNT(studio_film_stock) ||
        studio_film_pack(*s, id) != saved) return -1;
    return id;
}

static int studio_film_matches(struct studio_film_settings target)
{
    struct studio_film_settings actual = studio_film_read();
    return actual.style == target.style && actual.ba == target.ba &&
           actual.gm == target.gm &&
           lens_info.raw_picstyle == get_prop_picstyle_from_index(target.style);
}

static const char *studio_film_blocked(void)
{
    if (camera_model_id != MODEL_EOS_700D || !streq(firmware_version, "1.1.5"))
        return "Requires EOS 700D firmware 1.1.5.";
    if (!studio_film_props_ready() || !studio_film_valid(studio_film_read()))
        return "Camera settings unavailable. View recipes only.";
    if (is_movie_mode() || shooting_mode < SHOOTMODE_P || shooting_mode > SHOOTMODE_M)
        return "Switch to stills in P, Tv, Av or M.";
    if (studio_film_powering_off() || RECORDING || sensor_cleaning || lens_info.job_state ||
        get_halfshutter_pressed() || is_intervalometer_running())
        return "Camera busy. Release shutter and wait.";
    return 0;
}

static int studio_film_current_id(void)
{
    struct studio_film_settings original;
    int id = studio_film_unpack(studio_film_verified, &original);
    if (id <= 0 || studio_film_pack(original, 0) != studio_film_record ||
        !studio_film_props_ready() ||
        !studio_film_matches(studio_film_target(id))) return 0;
    return id;
}

/* English keys for the dashboard. The display layer handles translation. */
const char *studio_film_current(void)
{
    if (studio_film_busy) return "Checking";
    if (!studio_film_record) return "Original";
    int id = studio_film_current_id();
    return id ? studio_film_stock[id].name : "Adjusted";
}

static CONFIG_INT("studio.recent",studio_recent,0);
static CONFIG_INT("studio.stars",studio_stars,0);
static void scene_finish(int confirmed);
static void remember_stock(unsigned id)
{
    if (!id || id>10) return;
    unsigned code=id,used=1u<<id,at=4;
    for (unsigned i=0;i<7 && at<28;i++)
    {
        unsigned old=((unsigned)studio_recent>>(4*i))&15;
        if (old && old<=10 && !(used&(1u<<old)))
        { code|=old<<at;used|=1u<<old;at+=4; }
    }
    studio_recent=code;
    config_dirty=1;
}

static void studio_film_save(int backup, int verified)
{
    studio_film_record = backup;
    studio_film_verified = verified;
    config_dirty = 1;
}

static struct menu_entry *studio_film_style_control(void)
{
    struct menu_entry *style = entry_find_by_name("Expo", "Picture Style");
    if (!style || !style->select || style->priv != &lens_info.picstyle ||
        style->min != 1 || style->max != NUM_PICSTYLES) return NULL;
    return style;
}

static int studio_film_write_ok(int mode, int (*allowed)(void))
{
    return mode == shooting_mode && !studio_film_blocked() && (!allowed || allowed());
}

static int studio_film_cancelled(int (*allowed)(void));

/* Do not use menu_set_str_value_from_script here. The pickbox shortcut
 * could write lens_info directly instead of selecting a style on camera. */
static int studio_film_apply(struct studio_film_settings target,
                             struct menu_entry *style, int (*allowed)(void))
{
    int mode = shooting_mode;
    if (!studio_film_valid(target) || !studio_film_write_ok(mode, allowed)) return 0;
    studio_event_listen(ST_CH_FILM_APPLY);
    struct studio_film_settings sent = studio_film_read();
    if (!studio_film_valid(sent) || !studio_film_matches(sent) ||
        !studio_film_write_ok(mode, allowed)) return 0;
    studio_film_waiting = 1;
    if (sent.style != target.style)
    {
        style->select(style->priv, target.style - sent.style);
        sent.style = target.style;
    }
    int interrupted = !studio_film_write_ok(mode, allowed);
    if (!interrupted && sent.ba != target.ba)
    {
        lens_set_wbs_ba(target.ba);
        sent.ba = target.ba;
    }
    if (!studio_film_write_ok(mode, allowed)) interrupted = 1;
    if (!interrupted && sent.gm != target.gm)
    {
        lens_set_wbs_gm(target.gm);
        sent.gm = target.gm;
    }

    /* Drain in-flight requests even after MENU cancels a preview. Otherwise
     * the old values could appear to be restored before a late reply arrives.
     * No further writes, and no sleeps in the GUI or property manager task. */
    int stable = 0, confirmed = 0;
    unsigned start = get_ms_clock(), stable_at = start;
    for (;;)
    {
        unsigned now = get_ms_clock(), age = now - start;
        if (age >= 1000u || studio_film_powering_off() || RECORDING || is_movie_mode()) break;
        /* A Canon dialog may briefly become topmost while processing WB.
         * An unsafe camera or mode change remains a hard stop. A temporary
         * display change only invalidates the current read-back sample. */
        if (mode != shooting_mode || studio_film_blocked() ||
            studio_film_cancelled(allowed)) interrupted = 1;
        int ready = !allowed || allowed();
        /* Notifications may arrive before we start waiting, or multiple
         * times per property. Require two full readings 25 ms apart.
         * Recheck periodically even if the optional channel is unavailable. */
        unsigned delay = 50;
        if ((interrupted || ready) && studio_film_matches(sent))
        {
            if (!stable) { stable = 1; stable_at = now; }
            if (now - stable_at >= 25u) { confirmed = !interrupted; break; }
            delay = 25u - (now - stable_at);
        }
        else stable = 0;
        studio_event_wait(ST_CH_FILM_APPLY, MIN(delay, 1000u - age));
    }
    studio_film_waiting = 0;
    return confirmed;
}

#include "film_lv.inc"

static int studio_film_cancelled(int (*allowed)(void))
{
    /* During a cancelled preview, drain the triple already sent before
     * the worker restores the original. The restore itself must still run. */
    return allowed == film_lv_allowed && film_lv_action >= FILM_CANCEL;
}

static void studio_film_task(void *arg)
{
    int id = (int)(uintptr_t)arg;
    int confirmed = 0;
    struct studio_film_settings original;
    struct studio_film_settings before = studio_film_read();
    studio_film_issue = 0;
    if (studio_film_blocked()) goto done;
    if (!studio_film_valid(before) || !studio_film_matches(before) || !gui_menu_shown())
    {
        studio_film_issue = "Camera settings unavailable. View recipes only.";
        goto done;
    }
    if (studio_film_record)
    {
        if (studio_film_unpack(studio_film_record, &original) < 0)
        {
            studio_film_issue = "Invalid backup. Check settings manually.";
            goto done;
        }
    }
    else
    {
        if (!id) goto done;
        original = before;
    }

    struct menu_entry *style = studio_film_style_control();
    if (!style)
    {
        studio_film_issue = "Picture Style control not available.";
        goto done;
    }

    /* Save the initial settings before the first request. A failed or
     * partially acknowledged request keeps the same explicit restore path. */
    studio_film_save(studio_film_pack(original, 0), 0);
    if (studio_film_apply(id ? studio_film_target(id) : original, style, NULL))
    {
        studio_film_save(id ? studio_film_record : 0, id ? studio_film_pack(original, id) : 0);
        confirmed = 1;
    }
    else
        studio_film_issue = "Not confirmed. Check settings or restore original.";

done:
    /* FILM carries the menu stock number (0 = restore) and confirmation. */
    if (confirmed) remember_stock(id);
    scene_finish(confirmed);
    studio_rt_trace(ST_EV_FILM, id, confirmed);
    studio_film_busy = FILM_IDLE;
    extern void studio_capture_wake(void);
    studio_capture_wake();
    if (!studio_film_powering_off()) menu_redraw();
}

static void studio_load_stock(int id);
static MENU_SELECT_FUNC(studio_film_select)
{
    int id = (int)(uintptr_t)priv;
    /* menu_entry_select filters to SET. Also reject script-only callbacks. */
    if (id < 0 || id >= COUNT(studio_film_stock) || delta != 1 ||
        !entry_being_updated || entry_being_updated->priv != priv ||
        entry_being_updated->select != studio_film_select ||
        !gui_menu_shown() || studio_film_busy || (!id && !studio_film_record)) return;

    studio_load_stock(id);
}

static void studio_load_stock(int id)
{
    studio_film_last_row = id;
    studio_film_issue = 0;
    if (studio_film_blocked()) return;
    studio_film_busy = FILM_MENU;
    uint32_t task = task_create("film_apply", 0x1c, 0x2000, studio_film_task, (void*)(uintptr_t)id);
    if (!task || task == (uint32_t)-1)
    {
        studio_film_issue = "Camera busy. Release shutter and wait.";
        studio_film_busy = FILM_IDLE;
    }
}

/* Called inside the normal ML menu only. PLAY is otherwise a Q alias.
 * Return 1 when we own this press, including explicit refusal with feedback.
 * Starting a preview does not require enabling the SET+dial shortcut. */
static int studio_film_lv_from_menu(struct menu_entry *entry)
{
    if (!gui_menu_shown() || !lv || is_movie_mode() || RECORDING) return 0;
    const int id = entry && entry->select == studio_film_select
                 ? (int)(uintptr_t)entry->priv : -1;
    if (studio_film_busy) return 1;
    studio_film_last_row = id;
    studio_film_issue = studio_film_blocked();
    if (!studio_film_issue && (id < 1 || id >= COUNT(studio_film_stock)))
        studio_film_issue = "Select a film first.";
    if (!studio_film_issue && (!LV_NON_PAUSED || lv_dispsize != 1))
        studio_film_issue = "Set Live View to 1x.";
    if (!studio_film_issue && film_lv_begin(NULL, id, 1)) return 1;
    menu_redraw();
    return 1;
}

static MENU_UPDATE_FUNC(studio_film_update)
{
    int id = (int)(uintptr_t)entry->priv;
    struct studio_film_settings value;
    if (id < 0 || id >= COUNT(studio_film_stock)) return;
    /* With static first-line help, ML takes line two from the override. */
    if (entry->help2) MENU_SET_HELP("%s", entry->help2);
    if (id) value = studio_film_target(id);
    else if (studio_film_unpack(studio_film_record, &value) < 0)
    {
        MENU_SET_VALUE("%s", studio_film_record ? "Invalid backup" : "No backup");
        MENU_SET_ENABLED(0);
        MENU_SET_ICON(MNI_NEUTRAL, 0);
        if (studio_film_record)
            MENU_SET_WARNING(MENU_WARN_NOT_WORKING, "Invalid backup. Check settings manually.");
        else if (studio_film_issue && studio_film_last_row == 0)
            MENU_SET_WARNING(MENU_WARN_ADVICE, "%s", studio_film_issue);
        return;
    }

    int active = id && streq(studio_film_current(), studio_film_stock[id].name);
    /* Identify user slots reliably even if a long custom profile is loaded. */
    if (value.style >= 8) MENU_SET_VALUE("UserDef%d", value.style - 7);
    else MENU_SET_VALUE("%s", get_picstyle_name(get_prop_picstyle_from_index(value.style)));
    MENU_SET_RINFO("%s%d %s%d", value.ba > 0 ? "A" : value.ba < 0 ? "B" : "",
                   ABS(value.ba), value.gm > 0 ? "G" : value.gm < 0 ? "M" : "",
                   ABS(value.gm));
    MENU_SET_ICON(active ? MNI_ON : id ? MNI_NEUTRAL : MNI_ACTION, 0);
    MENU_SET_ENABLED(active || !id);
    if (!entry->selected) return;
    const char *reason = studio_film_blocked();
    if (reason) MENU_SET_WARNING(MENU_WARN_NOT_WORKING, "%s", reason);
    else if (studio_film_busy) MENU_SET_WARNING(MENU_WARN_INFO, "Checking camera settings...");
    else if (studio_film_issue && (studio_film_last_row < 0 || studio_film_last_row == id))
        MENU_SET_WARNING(MENU_WARN_ADVICE, "%s", studio_film_issue);
    else if (!config_autosave)
        MENU_SET_WARNING(MENU_WARN_ADVICE, "Autosave off. Save ML settings before power off.");
    else if (active && (pic_quality & 0x60000) && !(pic_quality & 0x10000))
        MENU_SET_WARNING(MENU_WARN_INFO, "Applied. RAW only, preview changes.");
    else if (id && (pic_quality & 0x60000) && !(pic_quality & 0x10000))
        MENU_SET_WARNING(MENU_WARN_ADVICE, "RAW only. Style affects the preview. SET to apply.");
    else if (active)
        MENU_SET_WARNING(MENU_WARN_INFO, "Applied. JPEG look, RAW data unchanged.");
}

#define STUDIO_FILM_ROW(id, title, style, ba, gm, desc) \
    { .name = title, .priv = (void *)(uintptr_t)(id), .icon_type = IT_ACTION, \
      .select = studio_film_select, .update = studio_film_update, \
      .help = desc, .help2 = "SET to apply. JPEG look, RAW data unchanged." },
static struct menu_entry studio_film_menu[] = {
    STUDIO_FILM_LIST(STUDIO_FILM_ROW)
    { .name = "Restore original", .icon_type = IT_ACTION,
      .select = studio_film_select, .update = studio_film_update,
      .help = "SET restores the first style and both WB shifts.",
      .help2 = "Use the same card and ML settings preset." }
};
#undef STUDIO_FILM_ROW
#undef STUDIO_FILM_LIST
