#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Install S28 private tables in an unpacked Studio build tree, before make."""
import argparse
from pathlib import Path

def apply(tree):
    src=tree/'src'
    if not (tree/'platform/700D.115').is_dir() or not (src/'studio_memory.h').is_file():
        raise ValueError("require the 700D.115 Studio build tree")
    header=Path(__file__).with_name('studio_ram.h')
    if (src/header.name).exists():raise ValueError("already applied")
    files={}
    def edit(name,old,new):
        s=files.get(name)
        if s is None:s=(src/name).read_text()
        if s.count(old)!=1:raise ValueError((name,old))
        files[name]=s.replace(old,new)
    inc='#include "studio_ram.h"\n'
    def table(name,decl,field,first=False):
        token=decl.split('[')[0].split()[-1]
        edit(name,decl,(inc if first else '')+f'#define {token} (studio_tables->{field})')
    edit('init.c','static void my_big_init_task()\n{',
         'extern int studio_tables_init(void);\nstatic void my_big_init_task()\n{')
    edit('init.c','if (magic_off_request != _set_at_startup)',
         'if (magic_off_request != _set_at_startup || !studio_tables_init())')

    table('property.c','static struct prop_handler property_handlers[256];','handlers',True)
    table('property.c','static unsigned property_list[256];','ids')
    # A duplicate subscriber consumes a handler slot, but not a property ID.
    # Reject the next overflow before writing either array.
    edit('property.c','    property_handlers[actual_num_handlers].handler = handler;',
         '''    if (!studio_tables || actual_num_handlers >= COUNT(property_handlers)) return;
    property_handlers[actual_num_handlers].handler = handler;''')
    edit('property.c','    if (global_token == NULL)\n    {',
         '    if (studio_tables && global_token == NULL)\n    {')
    # All early allocator calls run with fixed backing, including the
    # allocation for the real tables. Preserve the original memcheck_hdr.
    edit('mem.c','static uint16_t history[HISTORY_ENTRIES] = {0};\nstatic int history_index = 0;',
         '#include "studio_ram.inc"')
    entry=files['mem.c'].split('struct memcheck_entry\n{',1)[1].split('};',1)[0]
    if 'struct memcheck_entry\n{'+entry+'};' not in header.read_text():
        raise ValueError("unexpected audit record layout")
    edit('mem.c','struct memcheck_entry\n{'+entry+'};\n\nstatic struct memcheck_entry memcheck_entries[MEMCHECK_ENTRIES];','')
    for old in ('id >= MEMCHECK_ENTRIES','buf_pos >= MEMCHECK_ENTRIES',
                'int tries = MEMCHECK_ENTRIES','i < MEMCHECK_ENTRIES'):
        edit('mem.c',old,old.replace('MEMCHECK_ENTRIES','check_count'))
    edit('mem.c','for (int i = 0; i < check_count; i++)',
         'for (unsigned i = 0; i < check_count; i++)')
    edit('mem.c','for(buf_pos = 0; buf_pos < MEMCHECK_ENTRIES; buf_pos++)',
         'for(buf_pos = 0; buf_pos < check_count; buf_pos++)')
    edit('mem.c','for(int buf_pos = 0; buf_pos < MEMCHECK_ENTRIES; buf_pos++)',
         'for(unsigned buf_pos = 0; buf_pos < check_count; buf_pos++)')
    edit('mem.c','COUNT(memcheck_entries)','check_count')
    edit('mem.c','memcheck_bufpos %= MEMCHECK_ENTRIES;',
         'if (memcheck_bufpos==check_count) memcheck_bufpos=0;')
    m=files['mem.c']
    if m.count('sizeof(memcheck_entries)')!=2 or m.count('sizeof(history)')!=1:
        raise ValueError("unexpected display accounting")
    files['mem.c']=m.replace('sizeof(memcheck_entries)','sizeof(studio_tables->checks)').replace('sizeof(history)','sizeof(studio_tables->totals)')
    old='history_index = MOD(history_index + 1, HISTORY_ENTRIES);'
    if files['mem.c'].count(old)!=2:raise ValueError("history cursor")
    files['mem.c']=files['mem.c'].replace(old,'history_index = (history_index + 1) & history_mask;')
    edit('mem.c','int first_index = history_index + 1;',
         'int first_index = (history_index + 1) & (HISTORY_ENTRIES - 1);')
    edit('mem.c','while (history[first_index] == 0)',
         'while (first_index != history_index && history[first_index] == 0)')
    table('mem.c','static char memory_map[720];','map')

    edit('bmp.c','static int _bmp_draw_should_stop = 0;',inc+'static int _bmp_draw_should_stop = 0;')
    edit('bmp.c','        static int16_t lut[960];',
         '''        if (!studio_tables) return;
        int16_t * const lut = studio_tables->scale_x;''')
    edit('bmp.c','    static int16_t js_cache[720];',
         '''    if (!studio_tables) return;
    int16_t * const js_cache = studio_tables->zoom_x;''')
    table('tweaks.c','static int16_t anamorphic_bmp_y_lut[480];','squeeze_y',True)
    edit('tweaks.c','    if (likely(!anamorphic_preview)) return y;',
         '    if (likely(!anamorphic_preview) || !studio_tables) return y;')
    table('zebra.c','static uint16_t bm_lv_x_cache[BMP_W_PLUS - BMP_W_MINUS];','peak_x',True)
    edit('zebra.c','static void zebra_update_lut()\n{',
         '''static void zebra_update_lut()
{
    _Static_assert(BMP_W_PLUS - BMP_W_MINUS == COUNT(bm_lv_x_cache), "700D peak LUT");''')
    edit('zebra.c','        zebra_update_lut();',
         '        if (!studio_tables) return 0;\n        zebra_update_lut();')
    table('zebra.c','static int peak_scaling[256];','weights')
    edit('zebra.c','void FAST peak_disp_filter()\n{',
         'void FAST peak_disp_filter()\n{\n    if (!studio_tables) return;')

    table('lv-img-engio.c','static int vignetting_luma[0x100];','luma',True)
    table('lv-img-engio.c','static uint16_t vignetting_luma_n[0x100];','luma_count')
    table('lv-img-engio.c','static uint8_t vignetting_luma_max[0x100];','luma_hi')
    table('lv-img-engio.c','static uint8_t vignetting_luma_min[0x100];','luma_lo')
    edit('lv-img-engio.c','static MENU_UPDATE_FUNC(vignetting_graphs_update)\n{',
         'static MENU_UPDATE_FUNC(vignetting_graphs_update)\n{\n    if (!studio_tables) return;')
    # Empty radial bins are normal. Keep their pre-cleared average value.
    edit('lv-img-engio.c','        vignetting_luma[r] /= vignetting_luma_n[r];',
         '        if (vignetting_luma_n[r]) vignetting_luma[r] /= vignetting_luma_n[r];')
    for name,s in files.items():(src/name).write_text(s)
    (src/header.name).write_bytes(header.read_bytes())
    (src/'studio_ram.inc').write_bytes(header.with_suffix('.inc').read_bytes())

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('tree',type=Path)
    apply(p.parse_args().tree)
