"""Apply the camera-specific UI and input changes after apply_studio.py."""
from pathlib import Path

def edit(file, old, new):
    path=Path("src") / file
    src=path.read_text()
    if src.count(old)!=1:
        raise RuntimeError(f"Missing or ambiguous anchor in {path}: {old}")
    path.write_text(src.replace(old,new))

def after(file,anchor,extra):
    edit(file,anchor,anchor+"\n"+extra)

after('rbf_font.c','    zh_load_from_card();','''    extern void studio_load_rolls(void);
    studio_load_rolls();''')
after('menu.c','#include "film.inc"','static CONFIG_INT("studio.rolls",studio_rolls,1);')
after("studio_tools.inc","static struct menu_entry studio_preferences[] = {",'''    { .name="Film view", .priv=&studio_rolls, .max=1, .icon_type=IT_DICE,
      .choices=(const char *[]){"List","Rolls"}, .help="Use Q on Film to switch views in Studio." },
    { .name="LV film dial", .priv=&studio_film_lv_enabled, .max=1, .icon_type=IT_BOOL,
      .help="Photo LV at 1x. Hold SET and turn the dial." },''')
edit("studio_tools.inc","Eight color and monochrome looks. Browse before applying.",
     "Ten films. Press Q to switch between rolls and list.")
anchor='    /* Scrolling a control dial must never apply a film recipe. */'
edit("menu.c",anchor,'''    if (mode==2 && studio_style && menu->icon==ST_FILM &&
        entry->select==studio_film_select && !junkie_mode && !customize_mode &&
        !menu_lv_transparent_mode && !edit_mode)
    {
        studio_rolls=!studio_rolls;
        config_dirty=1;
        menu_redraw();
        return;
    }
''' + anchor)
anchor='static void st_row(struct menu *menu, struct menu_entry *e, struct menu_display_info *info,'
edit("studio_ui.inc",anchor,'#include "rolls.inc"\n\n'+anchor)
after("studio_ui.inc","    st_header(m,submenu!=NULL);",'''    if (m->icon==ST_FILM && !submenu && studio_rolls && st_roll_gallery(m,pos,total)) return 1;''')
edit("studio_ui.inc",'''            {51,60,74}, {23,19,80}, {85,82,80},
            {120,110,104}, {21,22,121},
            {96,86,83}, {98,4,19},
            {122,114,14}, {42,60,78}''','''            {51,60,74}, {91,15,19}, {80,84,89}, {91,19,15}, {118,15,104},
            {121,116,15}, {104,22,21}, {22,6,88}, {80,89,22},
            {40,90,79}, {42,60,78}''')
after("studio_ui.inc","    if (!a || !a[0]) a=\"INFO  Help\";",'''    const int roll_hint=e->select==studio_film_select && !studio_rolls;''')
after("studio_ui.inc","    const int roll_hint=e->select==studio_film_select && !studio_rolls;",
      '''    if (!warn && studio_film_lv_enabled && e->select==studio_jump && (unsigned)e->priv==1)
        b="SET opens. In photo LV hold SET and turn dial.";''')
edit("studio_ui.inc","    st_text(a,21,416,678,FONT_MED,ST_TEXT,ST_INK,0);",
     '''    st_text(a,21,416,roll_hint?532:678,FONT_MED,ST_TEXT,ST_INK,0);
    if (roll_hint) st_text("Q  Rolls",555,416,142,FONT_MED,ST_ACCENT,ST_INK,1);''')
anchor='int handle_common_events_by_feature(struct event * event)'
edit("gui-common.c",anchor,'''extern int studio_film_lv_active(void);
extern int studio_film_lv_key(struct event *event);
int studio_film_powering_off(void)
{
    return ml_shutdown_requested || pre_shutdown_requested;
}

''' + anchor)
anchor='    /* convert Q replacement events into BGMT_Q */'
edit("gui-common.c",anchor,'''    const int film_keys = studio_film_lv_active() || event->param == BGMT_UNPRESS_SET;
    if (film_keys && !studio_film_lv_key(event)) return 0;

'''+anchor)
after("gui-common.c","    if (handle_lv_afframe_workaround(event) == 0) return 0;",
      "    if (!film_keys && !studio_film_lv_key(event)) return 0;")
