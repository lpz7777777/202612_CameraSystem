"""Integrate the panels into S7's existing locked paint and handoff paths."""
from pathlib import Path

def update(file, changes):
    p=Path('src')/file
    text=p.read_text()
    for before, after in changes:
        if text.count(before)!=1:
            raise ValueError(f"{file}: unexpected number of matches for {before}")
        text=text.replace(before,after)
    p.write_text(text)

update('rbf_font.c',[('    font_large = *fontspec_font(FONT_LARGE);','''    font_large = *fontspec_font(FONT_LARGE);
    extern void studio_load_dials(void);
    studio_load_dials();''')])

update('dashboard.inc',[
    ('    const char *film;\n};','    const char *film;\n    int theme, focus_mode;\n};'),
    ('static int dash_present(int handoff)', '#include "panel.inc"\n\nstatic int dash_present(int handoff)'),
    ('ml_language, film && *film ? film : "--"', 'ml_language, film && *film ? film : "--",\n        panel_selected(), af_mode'),
    ('''               bmp_getpixel(27,33) != DASH_ACCENT || bmp_getpixel(28,438) != DASH_ACCENT ||
               bmp_getpixel(240,155) != DASH_RULE;''','''               !panel_intact(d.theme);'''),
    ('    if (full) dash_render(&d);', '''    if (d.theme) panel_render(&d, changed, full);
    else if (full) dash_render(&d);'''),
    ('    if (ok && full) ok = dash_copy(0, 0, 720, 480);', '''    if (ok && full) ok = dash_copy(0, 0, 720, 480);
    else if (ok && d.theme) ok = panel_copy(d.theme, changed);''')
])

# Both modes must read the same data, but only the standby task presents it.
p = Path('src/dashboard.inc')
s = p.read_text()
fields = s[s.index('    const char *film = studio_film_current();'):s.index('    int full = handoff')]
update('dashboard.inc', [
    (fields, '    struct dash_data d = panel_read();\n'),
    ('#include "panel.inc"', '#include "panel.inc"\n\nstatic struct dash_data panel_read(void)\n{\n' +
     fields + '    return d;\n}\n\n#include "panel_preview.inc"')
])
update('studio_ui.inc', [
    ('static int studio_draw_menus(struct menu *submenu)',
     '#include "panel_picker.inc"\n\nstatic int studio_draw_menus(struct menu *submenu)'),
    ('        struct menu_entry *selected=get_selected_menu_entry(m);',
     '        struct menu_entry *selected=get_selected_menu_entry(m);\n        if (panel_picker(selected)) return 1;')
])
