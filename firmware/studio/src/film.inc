/* SPDX-License-Identifier: GPL-2.0-or-later
 * 700D studio film recipes. Included by menu.c after entry_find_by_name's
 * declaration. Keep Canon's Picture Style definitions and WB mode untouched.
 * The only writers are Expo's Picture Style callback and ML's WB shift API.
 */
#include "picstyle.h"
#include "shoot.h"

#if !defined(CONFIG_700D_115) || !defined(FEATURE_PICSTYLE) || !defined(FEATURE_WHITE_BALANCE) || NUM_PICSTYLES != 10
#error Studio film requires the 700D.115 picture style and white balance implementation.
#endif

/* Checks ML's cached lengths before calling setters that need these properties.
 * A missing initial notification must never be mistaken for a valid zero. */
extern int studio_film_props_ready(void);
extern int config_autosave;

struct studio_film_settings
{
    int style;  /* 1 Auto, 2–7 built-ins, 8–10 user-defined. */
    int ba;     /* Positive = amber. */
    int gm;     /* Positive = green. */
};

/* IDs are persisted. Only append new recipes, never renumber existing ones. */
#define STUDIO_FILM_LIST(X) \
    X(1, "Paper Sun",   2,  3, -1, "Sun on paper, pale walls and warm afternoon light.") \
    X(2, "Peach Veil",  3,  2, -2, "Soft rose tones for portraits by a window.") \
    X(3, "Alpine Blue", 4, -2, -1, "Cool mountain shadows and clear blue skies.") \
    X(4, "Moss Rain",   5, -1,  3, "Cool greens for wet leaves and overcast walks.") \
    X(5, "Rose Hour",   6,  1, -3, "A pink cast for dusk, pale skies and reflections.") \
    X(6, "Cinder",      4,  4,  1, "Rich amber for brick, wood and the last sunlight.") \
    X(7, "Neon Ferry",  2, -4, -2, "Blue and magenta for city lights on dark water.") \
    X(8, "Salt Silver", 7,  0,  0, "Black and white for hard light, shape and texture.")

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

/* One config value keeps all three original settings and the last verified
 * recipe together, including when the user changes ML presets. Zero means
 * no snapshot. ID 0 with a snapshot means an interrupted/unverified change.
 * No camera settings are written on load, redraw, or menu navigation. */
static CONFIG_INT("studio.film.v1", studio_film_record, 0);
static volatile int studio_film_busy;
static int studio_film_last_row = -1;
static const char *studio_film_issue;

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
    if (ml_shutdown_requested || RECORDING || sensor_cleaning || lens_info.job_state ||
        get_halfshutter_pressed() || is_intervalometer_running())
        return "Camera busy. Release shutter and wait.";
    return 0;
}

/* English keys for the dashboard. The display layer handles translation. */
const char *studio_film_current(void)
{
    int saved = studio_film_record;
    if (studio_film_busy) return "Checking";
    if (!saved) return "Original";
    struct studio_film_settings original;
    int id = studio_film_unpack(saved, &original);
    if (id <= 0 || !studio_film_props_ready() ||
        !studio_film_matches(studio_film_stock[id].settings)) return "Adjusted";
    return studio_film_stock[id].name;
}

/* Do not use menu_set_str_value_from_script here. The pickbox shortcut
 * could write lens_info directly instead of selecting a style on camera. */
static int studio_film_apply(struct studio_film_settings target,
                             struct menu_entry *style)
{
    int mode = shooting_mode;
    if (studio_film_blocked() || !studio_film_valid(target)) return 0;
    if (lens_info.picstyle != (unsigned)target.style)
        style->select(style->priv, target.style - (int)lens_info.picstyle);
    if (mode != shooting_mode || studio_film_blocked()) return 0;
    if (lens_info.wbs_ba != target.ba) lens_set_wbs_ba(target.ba);
    if (mode != shooting_mode || studio_film_blocked()) return 0;
    if (lens_info.wbs_gm != target.gm) lens_set_wbs_gm(target.gm);

    /* Canon publishes these fields asynchronously. Require two matching
     * samples, without any sleeps in the GUI or property manager task. */
    int matches = 0;
    for (int i = 0; i < 40; i++)
    {
        msleep(25);
        if (mode != shooting_mode || studio_film_blocked()) return 0;
        matches = studio_film_matches(target) ? matches + 1 : 0;
        if (matches == 2) return 1;
    }
    return 0;
}

static void studio_film_task(void *arg)
{
    int id = (int)(uintptr_t)arg;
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

    struct menu_entry *style = entry_find_by_name("Expo", "Picture Style");
    if (!style || !style->select || style->priv != &lens_info.picstyle ||
        style->min != 1 || style->max != NUM_PICSTYLES)
    {
        studio_film_issue = "Picture Style control not available.";
        goto done;
    }

    /* Save the initial settings before the first request. A failed or
     * partially acknowledged request keeps the same explicit restore path. */
    studio_film_record = studio_film_pack(original, 0);
    config_dirty = 1;
    if (studio_film_apply(id ? studio_film_stock[id].settings : original, style))
        studio_film_record = id ? studio_film_pack(original, id) : 0;
    else
        studio_film_issue = "Not confirmed. Check settings or restore original.";
    config_dirty = 1;

done:
    studio_film_busy = 0;
    if (!ml_shutdown_requested) menu_redraw();
}

static MENU_SELECT_FUNC(studio_film_select)
{
    int id = (int)(uintptr_t)priv;
    /* menu_entry_select filters to SET. Also reject script-only callbacks. */
    if (id < 0 || id >= COUNT(studio_film_stock) || delta != 1 ||
        !entry_being_updated || entry_being_updated->priv != priv ||
        entry_being_updated->select != studio_film_select ||
        !gui_menu_shown() || studio_film_busy || (!id && !studio_film_record)) return;

    studio_film_last_row = id;
    studio_film_issue = 0;
    if (studio_film_blocked()) return;
    studio_film_busy = 1;
    uint32_t task = task_create("film_apply", 0x1c, 0x2000, studio_film_task, priv);
    if (!task || task == (uint32_t)-1)
    {
        studio_film_issue = "Camera busy. Release shutter and wait.";
        studio_film_busy = 0;
    }
}

static MENU_UPDATE_FUNC(studio_film_update)
{
    int id = (int)(uintptr_t)entry->priv;
    struct studio_film_settings value;
    if (id < 0 || id >= COUNT(studio_film_stock)) return;
    /* With static first-line help, ML takes line two from the override. */
    if (entry->help2) MENU_SET_HELP("%s", entry->help2);
    if (id) value = studio_film_stock[id].settings;
    else if (studio_film_unpack(studio_film_record, &value) < 0)
    {
        MENU_SET_VALUE("%s", studio_film_record ? "Invalid backup" : "No backup");
        MENU_SET_ENABLED(0);
        MENU_SET_ICON(MNI_NEUTRAL, 0);
        if (studio_film_record)
            MENU_SET_WARNING(MENU_WARN_NOT_WORKING, "Invalid backup. Check settings manually.");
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
    else if (studio_film_issue && studio_film_last_row == id)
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
