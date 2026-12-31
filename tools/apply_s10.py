"""S10: extend a fresh S9 tree. Abort if the expected hooks moved."""
from pathlib import Path
import shutil
import s10_params

src = Path("src")
root = Path(__file__).resolve().parents[1] / "firmware/s10"
s10_params.apply(src)
for name in ("popup_paint.inc", "popups.inc", "slots.inc"):
    shutil.copyfile(root / name, src / name)

def change(name, *edits):
    path = src / name
    data = path.read_text()
    for anchor, replacement, *count in edits:
        if data.count(anchor) != (count[0] if count else 1):
            raise ValueError(f"{name}: {anchor!r} found {data.count(anchor)} times")
        data = data.replace(anchor, replacement)
    path.write_text(data)

# Palette 102 is blue-grey in the shooting dialog and nearly black in the
# menu. Share an invariant grey edge tone between both LCD hosts.
change("panel.inc", ("i>=4 ? 102 : PN_SKY", "i>=4 ? COLOR_GRAY(41) : PN_SKY"))
change("dashboard.inc",
       ('#include "panel.inc"', '#include "panel.inc"\n#include "popup_params.inc"'),
       ("lens_info.ae, lens_info.wb_mode,", "lens_info.ae, pop_photo_wb(),"),
       ('#include "panel_preview.inc"', '#include "panel_preview.inc"\n#include "popups.inc"'),
       ('static int dash_tick(void)\n{', '''static int dash_tick(void)
{
    if (studio_popup_active()) { pop_tick(); return 1; }'''))
change("shoot.c",
       ("else if (dash_visible || dash_touch ||", "else if (studio_popup_active() || dash_visible || dash_touch ||"))
change("gui-common.c",
       ("    extern int studio_dashboard_event(int key);", """    extern int studio_pop_event(struct event *);
    if (!studio_pop_event(event)) return 0;
    extern int studio_dashboard_event(int key);"""))
change("film.inc",
       ("/* Keep the S2 restore record", '#include "slots.inc"\n\n/* Keep the S2 restore record'),
       ("studio_film_stock[id].settings", "studio_film_target(id)", 3))
change("film_lv.inc", ("studio_film_stock[id].settings", "studio_film_target(id)", 2))
blit = "if (!shelf_blit(4+4*id,136,315,448,60)) return 0;"
# Slot 23 can briefly be neutral grey as Canon restores the palette.
# Native 700D colour 4 is the stable dark orange used in panel previews.
# Decode only literal pixel/run colours. Never remap commands or background samples.
change("shelf.inc",
       ("if (p[i]) dest[col+i]=p[i];","if (p[i]) dest[col+i]=p[i]==COLOR_DARK_ORANGE_MOD ? 4 : p[i];"),
       ("if (*p) memset(dest+col,*p,n);","if (*p) memset(dest+col,*p==COLOR_DARK_ORANGE_MOD ? 4 : *p,n);"),
       (blit, blit + '''
        static const char *const tags[] = {"INFO  --","INFO  U1","INFO  U2","INFO  U3"};
        int slot = studio_slot(id);
        shelf_center(tags[slot],644,338,132,FONT_MED,slot?ST_ACCENT:ST_DIM,ST_INK);'''))

opening = "static volatile int studio_menu_opening;"
play = "    if (button_code == BGMT_PLAY && !IS_FAKE(event) && menu &&"
change("menu.c",
       (opening,opening+'''
extern int studio_popup_active(void);
extern void studio_popup_draw(void);
extern void studio_popup_closed(void);
extern void studio_popup_native(void);
extern int studio_popup_cancelled(void);
int studio_popup_host(void)
{
    return menu_shown && !studio_menu_opening && studio_menu_lcd &&
           !studio_preview && !lv && CURRENT_GUI_MODE == GUIMODE_ML_MENU &&
           gui_state == GUISTATE_PLAYMENU && DISPLAY_IS_ON && !EXT_MONITOR_CONNECTED;
}'''),
       ("static volatile unsigned studio_film_flips;", """static volatile unsigned studio_film_flips;
static volatile unsigned studio_pop_exit_flips;
static uint32_t studio_pop_exit_at;
static volatile uintptr_t studio_pop_page;

static int studio_pop_returning(void)
{
    /* Both swaps happen while the display state machine is between
     * OFF and ON, including the first ShootOlcApp update. The exact page
     * pair was captured on entry. Do not power the LCD on or take ownership. */
    return studio_pop_exit_flips && studio_menu_returning && studio_pop_page &&
        !menu_shown && !lv && !LV_PAUSED && !EXT_MONITOR_CONNECTED &&
        !ml_shutdown_requested && !sensor_cleaning && !lens_info.job_state &&
        !is_movie_mode() && get_ms_clock()-studio_pop_exit_at <= 320U &&
        (gui_state == GUISTATE_IDLE || gui_state == GUISTATE_PLAYMENU) &&
        (!CURRENT_GUI_MODE || CURRENT_GUI_MODE == GUIMODE_ML_MENU) &&
        (((uintptr_t)bmp_vram_raw() ^ studio_pop_page) & ~0x80000u) == 0;
}"""),
       ("    unsigned left = studio_film_flips;", """    if (studio_pop_returning())
    {
        --studio_pop_exit_flips;
        bmp_idle_copy(0,0);
        return;
    }
    unsigned left = studio_film_flips;"""),
       ("    if (!direct) close_canon_menu();", """    if (was_popup && studio_menu_returning)
    {
        studio_pop_exit_at = get_ms_clock();
        uintptr_t page = (uintptr_t)bmp_vram_raw();
        studio_pop_page = (page & 0xfff) == 0x100 ? page : 0;
        studio_pop_exit_flips = 2;
    }
    if (!direct) close_canon_menu();
    if (was_popup && studio_pop_returning() && !CURRENT_GUI_MODE &&
        gui_state == GUISTATE_IDLE && !canon_gui_front_buffer_disabled())
        canon_gui_disable_front_buffer(0);"""),
       ("        studio_menu_returning = 0;", """        studio_pop_exit_flips = 0;
        studio_pop_page = 0;
        studio_menu_returning = 0;"""),
       ("    menu_damage = 0;\n    //~ g_submenu_width", """    menu_damage = 0;
    if (studio_popup_active()) { studio_popup_draw(); return; }
    //~ g_submenu_width"""),
       ("    if (menu_shown || arrow_keys_shortcuts_active())", """    if (studio_popup_active()) return 1;
    if (menu_shown || arrow_keys_shortcuts_active())"""),
       ("if (!studio_preview && studio_home && !junkie_mode)",
        "if (!studio_popup_active() && !studio_preview && studio_home && !junkie_mode)"),
       ("studio_direct_quick = studio_menu_lcd &&", "studio_direct_quick = !studio_popup_active() && studio_menu_lcd &&"),
       ("    if (!studio_direct_quick) piggyback_canon_menu();", """    if (studio_popup_active())
    {
        studio_film_flips = 2;
        piggyback_canon_menu();
        studio_film_flips = 0;
    }
    else if (!studio_direct_quick) piggyback_canon_menu();"""),
       ("if (studio_preview == 2) gui_stop_menu();",
        "if (studio_preview == 2 || studio_popup_cancelled()) gui_stop_menu();"),
       ("    menu_shown = false;\n    studio_preview = 0;", """    menu_shown = false;
    int was_popup = studio_popup_active();
    if (was_popup) studio_popup_closed();
    studio_preview = 0;"""),
       ("        if (accepted) return;", "        if (accepted) { if (was_popup) studio_popup_native(); return; }"),
       (play,'''    if (button_code == BGMT_INFO && !IS_FAKE(event) && menu &&
        menu->icon == ST_FILM && studio_style && !customize_mode && !junkie_mode &&
        !SUBMENU_OR_EDIT && !menu_lv_transparent_mode && !menu_help_active)
    {
        struct menu_entry *e = get_selected_menu_entry(menu);
        if (studio_film_busy || (e && e->select == studio_film_select &&
            studio_slot_next((int)(uintptr_t)e->priv))) return 0;
    }
''' + play))
