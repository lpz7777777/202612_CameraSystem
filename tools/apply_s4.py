"""Layer the full-screen shelf and six-row index over a clean S3 tree."""
import runpy
from pathlib import Path
runpy.run_path(str(Path(__file__).with_name('s4_keys.py')))
ui=Path('src/studio_ui.inc')
src=ui.read_text()

def change(old,new):
    global src
    if src.count(old)!=1:
        raise ValueError(f'Missing or ambiguous S3 UI anchor {old}')
    src=src.replace(old,new)

# Use exactly the same live-view controls and status bar as S3.
lv=Path('src/rolls.inc').read_text()
start=lv.index('/* Only the HUD.')
Path('src/s4_lv_hud.inc').write_text(lv[start:])
change('#include "rolls.inc"','#include "shelf.inc"\n#include "s4_lv_hud.inc"')
change('    if (m->icon==ST_FILM && !submenu && studio_rolls && st_roll_gallery(m,pos,total)) return 1;\n','')
change('    int rows=8;', '''    if (m->icon==ST_FILM && !submenu)
    {
        bmp_fill(ST_INK,0,0,720,480);
        if (studio_rolls && shelf_render(m)) return 1;
        bmp_fill(ST_INK,0,0,720,480);
        shelf_index(m,pos,total);
        return 1;
    }
    int rows=8;''')
# Retire the old swatch row. Generic menus and favorites stay with ML.
first=src.index('    else if (menu->icon==ST_FILM)\n')
last=src.index('    else if (menu->icon==ST_TOOLS)\n',first)
src=src[:first]+src[last:]
change('static void st_footer(', 'static uint8_t *roll_data;\nstatic void st_footer(')
change('const int roll_hint=e->select==studio_film_select && !studio_rolls;',
       'const int roll_hint=e->select==studio_film_select && !studio_rolls && roll_data;')
ui.write_text(src)
