"""700D ARMv5TE: interwork only private cold functions. Keep public module ABI."""
from pathlib import Path
import re
d=Path("src")
def compact(file,fn):
    p=d/file
    s=p.read_text()
    for name in fn.split():
        rx=r'^(static +(?:int|unsigned|void|char\s*\*|const char\s*\*)\s*)('+name+r'\s*\()'
        s,n=re.subn(rx,r'\1__attribute__((target("thumb"))) \2',s,flags=re.M)
        assert n,(name,file)
    p.write_text(s)
compact('menu.c','menu_pack_flags menu_unpack_flags menu_parse_flags_line menu_reload_flags menu_save_unloaded_flags menu_save_flags config_menu_reload_flags')
compact('studio_update.inc','sl_safe sl_read_hash sl_equal sl_hash_path sl_no_tickets sl_manifest sl_names sl_stage_files sl_vacant sl_move sl_commit sl_run')
compact('module.c','module_load_symbols module_valid_filename module_update_core_symbols _module_load_all _module_unload_all module_menu_update module_submenu_update module_show_about_page module_load_offline_strings module_unload_offline_strings')
compact('cr2_preview.inc','cr_at cr_eoi cr_scan cr_prepare cr_pair cr_same cr_commit')
compact('lab.inc','lab_thumbnail lab_codec')
compact('menu.c','menu_open menu_close entry_guess_icon_type entry_guess_enabled menu_update_split_pos menu_update_usage_counters menu_ensure_canon_dialog menu_show_version draw_longpress_indicator check_duplicate_entries select_menu_recursive')
compact('debug.c','CopyMLDirectoryToRAM_BeforeFormat CopyMLFilesToRAM_BeforeFormat CopyMLFilesBack_AfterFormat')
compact('studio_link_io.inc','sl_path sl_read')
compact('studio_update.inc','sl_receive')
compact('rs_worker.inc','rs_execute')
compact('config.c','get_char_from_config_file read_line config_auto_parse set_config_var_struct config_preset_scan config_choose_startup_preset')
compact('pending.inc','q_safe_path q_read q_create q_identify q_matches q_bind q_same q_source_ok q_capture q_receipt q_retire q_restore_job')
compact('lab.inc','q_finish_raw')
# Leave task entry points, the boot sequence and interrupt handlers untouched.
compact('lab.inc','lab_develop')
compact('menu.c','menu_redraw_do')
p=d/'dashboard.inc'
s=p.read_text()
a=s.index('static void dash_center(')
b=s.index('#include "panel.inc"')
s=s[:a]+'#pragma GCC push_options\n#pragma GCC target("thumb")\n'+s[a:b]+'#pragma GCC pop_options\n#pragma GCC target("arm")\n'+s[b:]
p.write_text(s)
p=d/'mem.c'
s=p.read_text()
for name in ['meminfo_display','mem_pool_display','mem_total_display']:
    a='static MENU_UPDATE_FUNC('+name+')'
    assert s.count(a)==1
    s=s.replace(a,'static __attribute__((target("thumb"))) MENU_UPDATE_FUNC('+name+')')
p.write_text(s)
