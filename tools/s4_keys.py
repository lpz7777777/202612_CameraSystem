"""Apply shelf navigation to the temporary ML source tree after apply_s3.py."""
from pathlib import Path

path = Path("src/menu.c")
source = path.read_text()


def replace_once(old, new):
    global source
    if source.count(old) != 1:
        raise RuntimeError(f"Expected a single S3 anchor in {path}: {old!r}")
    source = source.replace(old, new)


replace_once('#include "studio_ui.inc"',
             '#include "shelf_keys.inc"\n#include "studio_ui.inc"')
replace_once('        studio_rolls=!studio_rolls;',
             '        shelf_reset();\n        studio_rolls=!studio_rolls;')
replace_once('    // start in my menu, if configured',
             '    shelf_reset();\n    // start in my menu, if configured')
replace_once('    menu_shown = false;\n\n    customize_mode = 0;',
             '    menu_shown = false;\n    shelf_reset();\n\n    customize_mode = 0;')
replace_once('    menu_make_sure_selection_is_valid();\n\n    struct menu * submenu = 0;',
             '''    menu_make_sure_selection_is_valid();
    if (shelf_category)
    {
        struct menu *top = get_selected_toplevel_menu();
        if (!top || top->icon != ST_FILM) shelf_category = 0;
    }

    struct menu * submenu = 0;''')
old_switch = '''    switch( button_code )
    {
    case BGMT_MENU:'''
replace_once(old_switch, '''    if (shelf_handle_key(menu, event, button_code, roll_data != NULL))
    {
        menu_damage = 1;
        menu_needs_full_redraw = 1;
    }
    else switch( button_code )
    {
    case BGMT_MENU:''')
path.write_text(source)
