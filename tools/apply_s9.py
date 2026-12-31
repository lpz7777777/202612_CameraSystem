"""S9 integration. Run only in a fresh 700D.115 tree after apply_s8.py."""
from pathlib import Path
import shutil
import s9_quick
import s9_iris

SRC = Path("src")
EXTRA = Path(__file__).resolve().parents[1] / "firmware/s9"


def change(name, pairs):
    path = SRC/name
    source = path.read_text()
    for anchor, new in pairs:
        if source.count(anchor) != 1:
            raise ValueError(f"Unexpected {name} integration point: {anchor!r}")
        source = source.replace(anchor, new)
    path.write_text(source)


s9_iris.apply(SRC)
s9_quick.apply(SRC)
shutil.copyfile(EXTRA/"surface.inc", SRC/"surface.inc")
change("bmp.c", [
    ("static int bmp_idle_flag = 0;", """static int bmp_idle_flag = 0;
#ifdef CONFIG_700D_115
static struct task *volatile studio_painter;
static uint8_t *volatile studio_surface;
void studio_bmp_target(uint8_t *surface)
{
    /* BMP_LOCK covers the entire bind, render and unbind. Do not
     * redirect a different task writing e.g. a system notification. */
    studio_painter = 0;
    studio_surface = surface;
    if (surface) studio_painter = current_task;
}
#endif"""),
    ("    uint8_t *bmp_buf = bmp_idle_flag ?", """    #ifdef CONFIG_700D_115
    if (studio_painter && studio_painter == current_task)
        return studio_surface;
    #endif
    uint8_t *bmp_buf = bmp_idle_flag ?""")
])
change("state-object.c", [
    ("        studio_film_before_flip();", """        extern void studio_dashboard_before_flip(void);
        studio_dashboard_before_flip();
        studio_film_before_flip();""")
])
change("gui.c", [
    ("        void(*f)(struct event *) = funcs[index];", """        #ifdef CONFIG_700D_115
        int olc_event = event->type == 0 && event->param == GMT_OLC_INFO_CHANGED;
        #endif
        void(*f)(struct event *) = funcs[index];"""),
    ("        studio_dashboard_check_dialog();", """        studio_dashboard_check_dialog();
        extern void studio_dashboard_changed(void);
        if (olc_event) studio_dashboard_changed();""")
])

p = SRC/"dashboard.inc"
d = p.read_text()
oldcopy = d[d.index("/* A single exposure cell"):d.index("/* Called only under BMP_LOCK.")]
change("dashboard.inc", [
    (oldcopy, ""),
    ("static void dash_yield(int restore)", '#include "surface.inc"\n\nstatic void dash_yield(int restore)'),
    ("    int owned = studio_front_drop();", """    dash_dial_budget = 0;
    dash_committed = 0;
    int owned = studio_front_drop();"""),
    ("    if (!studio_dashboard && !dash_visible && !dash_swallow) return 1;", """    if (!studio_dashboard && !dash_visible && !dash_swallow) return 1;
    if (dash_visible && (key == BGMT_WHEEL_LEFT || key == BGMT_WHEEL_RIGHT ||
                         key == BGMT_WHEEL_UP || key == BGMT_WHEEL_DOWN))
    {
        dash_dial_time = get_ms_clock();
        dash_dial_budget = 2;
    }
    else if (key != GMT_OLC_INFO_CHANGED) dash_dial_budget = 0;"""),
    ("    if (now - last_post < 40U)", "    if (now - last_post < 25U)"),
    ("    struct dash_data d = panel_read();", """    dash_paint_id = dash_flips;
    dash_output = dash_lcd();
    if (!dash_output) return 0;
    struct dash_data d = panel_read();"""),
    ("               !panel_intact(d.theme);", """               dash_output != dash_shown || dash_paint_id != dash_shown_id ||
               !panel_intact(d.theme) || dash_damaged();"""),
    ("        if (!full && !changed) return 1;", """        if (!full && !changed) return 1;
        /* Classic numerals use the footer as a scratchpad. Always
         * compose that footer before using this surface as a reference. */
        if (!d.theme && dash_canvas) full = 1;"""),
    ("    bmp_draw_to_idle(1);", """    dash_committed = 0;
    dash_source = dash_canvas ? dash_canvas : bmp_vram_idle();
    if (!dash_source) { dash_refresh=1; return 0; }
    studio_bmp_target(dash_source);"""),
    ("    bmp_draw_to_idle(0);", "    studio_bmp_target(0);"),
    ("    if (!(handoff ? studio_front_adopt() : studio_front_take())) return 0;", """    if (dash_paint_id != dash_flips || dash_lcd() != dash_output ||
        !(handoff ? studio_front_adopt() : studio_front_take()))
    {
        dash_refresh = 1;
        return 0;
    }"""),
    ("        dash_yield(!handoff);", """        dash_refresh = 1;
        /* A flip inside the same shooting dialog is a lost copy, not
         * an exit. Do not show Canon for the entire settle delay. */
        if (!handoff && dash_visible && dash_ready() &&
            !studio_menu_handoff() && (studio_front_held() || studio_front_repair()))
        {
            studio_dashboard_changed();
            return 0;
        }
        dash_yield(!handoff);"""),
    ("    last = d;", """    dash_shown = dash_output;
    dash_shown_id = dash_paint_id;
    last = d;
    dash_committed = 1;"""),
    ("    BMP_LOCK(\n        dash_present(0);", """    dash_prepare();
    BMP_LOCK(
        dash_present(0);"""),
    (" * no extra stack, task or timer. Idle ticks compare fields and three\n * registration marks, with no idle bitmap writes.", """ * no extra stack, task or timer. Verify a different set of rows on
 * each tick so even isolated screen damage will be noticed.""")
])
