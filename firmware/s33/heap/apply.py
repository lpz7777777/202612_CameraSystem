"""S33 heap isolation and ARMv5 compaction. Run after S32 from the source root."""
from pathlib import Path
import re
import shutil

here = Path(__file__).resolve().parent
src = Path("src")
assert __debug__ and "CONFIG_MALLOC_STRUCT_V2" in Path("platform/700D.115/internals.h").read_text()


def edit(name, old, new):
    p = src / name
    s = p.read_text()
    assert s.count(old) == 1, (name, old)
    p.write_text(s.replace(old, new))


for name in ("heap_status.inc", "suite_request.inc"):
    shutil.copyfile(here / name, src / name)

edit("mem.h", "int GetFreeMemForMalloc();",
     "int GetFreeMemForMalloc();\nint studio_heap_stat(unsigned *out);")
edit("mem.c", '#include "jp_memory.inc"', '#include "jp_memory.inc"\n#include "heap_status.inc"')
anchor = "    allocators[allocator_index].mem_used += len + 2 * MEM_SEC_ZONE;"
edit("mem.c", anchor, anchor + """
    if (!allocator_index && (unsigned)allocators[0].mem_used > studio_small_peak)
        studio_small_peak = allocators[0].mem_used;""")

p = src / "exmem.c"
s = p.read_text()
s = s.replace("extern void* _malloc(size_t size);\nextern void _free(void* ptr);",
              '#include "arm-mcr.h"')
a = s.index("typedef struct\n{")
b = s.index("static struct semaphore *alloc_sem", a)
assert "} alloc_msg_t;" in s[a:b]
s = s[:a] + s[b:]
a = s.index("static void allocCBR(")
b = s.index("unsigned int exmem_save_buffer", a)
s = s[:a] + '#include "suite_request.inc"\n\n' + s[b:]
for contig, fn in enumerate(("AllocateMemoryResource", "AllocateContinuousMemoryResource")):
    a = s.index("    alloc_msg_t *suite_info = _malloc(sizeof(alloc_msg_t));")
    b = s.index("\n}", a)
    assert fn + "(size, allocCBR," in s[a:b] and "_free(suite_info);" in s[a:b]
    s = s[:a] + f"    return suite_request(size, {contig});" + s[b:]
assert "alloc_msg_t" not in s and "_free(suite_info)" not in s
p.write_text(s)

# Preserve ARM for all task and native callback entry points, public symbols,
# ABI stubs, the codec, raw pixel loops and boot. Only local control code and
# ML's private menu callbacks are interworked on the 700D.
for name, functions in {
    "menu.c": """menu_add_internal menu_entry_select menu_entry_process menu_display
                 entry_default_display_info menu_numeric_toggle_fast round_to_R10
                 round_to_R20 studio_preview_ready""",
    "panel.inc": "panel_header panel_footer",
    "dashboard.inc": "dash_present dash_tick",
    "studio_ui.inc": "st_footer",
    "film.inc": "studio_film_apply studio_film_update",
    "job_center.inc": "job_center_update",

    "lab.inc": "lab_publish lab_note lab_check_file lab_pages lab_enqueue job_wait lab_retry_sources",
    "lab_shot.inc": "lab_path",
    "burst.inc": "lab_split",
    "s30_pages.inc": "s30_take",

    "shelf_keys.inc": "shelf_handle_key",

    "cr2_preview.inc": "cr_develop",
    "pause.inc": "lab_park lab_after_play",
    "recent.inc": "lab_remember",
    "pressure.inc": "lab_pressure_wait lab_retry_sources",
}.items():
    p = src / name
    s = p.read_text()
    for fn in functions.split():
        rx = (r'^(static )((?:(?:EXCLUDES|REQUIRES)\(\w+\)\s+)?'
              r'(?:(?:int|void|unsigned|const char\s*\*)\s*' + fn + r'\s*\('
              r'|MENU_UPDATE_FUNC\(' + fn + r'\)))')
        s, n = re.subn(rx, r'\1__attribute__((target("thumb"))) \2', s, flags=re.M)
        assert n, (name, fn)
    p.write_text(s)

for name in ("shoot.c", "debug.c", "zebra.c", "fps-engio.c", "tweaks.c",
             "studio_tools.inc", "focus.c", "lens.c", "hdr.c", "powersave.c",
             "personal.inc", "movtweaks.c", "config.c", "bitrate.c", "beep.c",
             "monitor.inc", "lv-img-engio.c", "studio_link.inc", "rs_console.inc"):
    p = src / name
    s, n = re.subn(r'^static MENU_UPDATE_FUNC\(',
                   'static __attribute__((target("thumb"))) MENU_UPDATE_FUNC(',
                   p.read_text(), flags=re.M)
    assert n, name
    p.write_text(s)

# Cross-mode calls into low-address DryOS stubs require an ARM caller.
# This callback pre-dates S33. Audit the final linked image as well.
edit("mem.c",'static __attribute__((target("thumb"))) MENU_UPDATE_FUNC(meminfo_display)',
     'static MENU_UPDATE_FUNC(meminfo_display)')
