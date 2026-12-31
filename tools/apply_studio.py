"""Apply the Studio integration to a clean, pinned, Chinese-enabled source tree."""
from pathlib import Path

def replace(path, old, new):
    file = Path("src") / path
    text = file.read_text()
    if text.count(old) != 1:
        raise ValueError(f"{path} anchor changed: {old!r}")
    file.write_text(text.replace(old, new))

def before(anchor, code):
    replace("menu.c", anchor, code + "\n" + anchor)

before('#include "zh_menu.inc"', '''#define ST_QUICK (-19)
#define ST_FILM (-20)
#define ST_TOOLS (-21)
#include "film.inc"
#include "studio_tools.inc"''')
before('static EXCLUDES(menu_sem)\nvoid menus_display(', '#include "studio_ui.inc"')
before('    // how many tabs should we display?', '''    if (studio_draw_menus(submenu))
    {
        give_semaphore(menu_sem);
        return;
    }
''')
before('    menu_find_by_name( "Audio",', '''    menu_find_by_name("Quick", ST_QUICK);
    menu_find_by_name("Film", ST_FILM);
    menu_find_by_name("Tools", ST_TOOLS);''')
before('    struct menu *m = menu_find_by_name( "Modules", 0 );', '''    menu_add("Prefs", studio_preferences, COUNT(studio_preferences));
    menu_add("Quick", studio_shortcuts, COUNT(studio_shortcuts));
    menu_add("Film", studio_film_menu, COUNT(studio_film_menu));
    menu_add("Tools", studio_tools, COUNT(studio_tools));
''')
before('    /* note: entry->select() can delete itself', '''    /* Scrolling a control dial must never apply a film recipe. */
    if (mode != 3 && (entry->select == studio_film_select || entry->select == studio_jump))
        return;
''')
before('    // start in my menu, if configured', '''    if (studio_home && !junkie_mode)
    {
        menu_first_by_icon = ST_QUICK;
        select_menu_by_icon(ST_QUICK);
    }
''')
replace('menu.c', 'if (is_menu_active("Help"))\n                menu_show_version();',
        'if (!studio_style && is_menu_active("Help"))\n                menu_show_version();')
# Keep Classic mode, the edit overlay and icon lookups within the original table.
anchor = "        code = -code-1;"
replace("bmp.c", anchor, '''        if (code == -19) code = ICON_ML_MYMENU;
        if (code == -20) code = ICON_ML_MOVIE;
        if (code == -21) code = ICON_ML_DISPLAY;
''' + anchor)
anchor = "static uint32_t prop_get_ack(uint32_t property)"
replace("property.c", anchor, '''int studio_film_props_ready(void)
{
    return prop_get_prop_len(PROP_PICTURE_STYLE) == 4 &&
           prop_get_prop_len(PROP_WBS_BA) == 4 &&
           prop_get_prop_len(PROP_WBS_GM) == 4 &&
           prop_get_prop_len(PROP_SHOOTING_MODE_2) > 0;
}

''' + anchor)
