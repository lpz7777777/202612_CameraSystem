"""Apply the Studio 700D.115 runtime to a fresh S15a source tree."""
from pathlib import Path
import shutil

src = Path("src")
root = Path(__file__).resolve().parents[1] / "firmware/s16/runtime"
for f in ("studio_runtime.h", "runtime.inc"):
    shutil.copyfile(root/f, src/f)


def edit(name, *items):
    p = src/name
    text = p.read_text()
    for old,new in items:
        if text.count(old)!=1:
            raise ValueError((name,old,text.count(old)))
        text=text.replace(old,new)
    p.write_text(text)


edit("mem.h", ("#define MEM_LAB_CODE", """#define MEM_ST_PREFETCH 64 /* optional regular memory in idle playback only */
#define MEM_LAB_CODE"""))
edit("mem.c",
    ("static void *memcheck_malloc(", """/* Serialized by mem_sem. Use existing metadata so no allocation
 * gains a private prefix and the original DMA alignment is unchanged. */
#define ST_TRACKED (MEM_LAB|MEM_LAB_PIN|MEM_LAB_CODE)
volatile unsigned studio_rt_peak,studio_rt_denied;
static unsigned rt_used;
static void *memcheck_malloc("""),
    ("    alloc_total += len;", """    if (flags&ST_TRACKED)
    {
        rt_used+=len;
        studio_rt_peak=MAX(studio_rt_peak,rt_used);
    }
    alloc_total += len;"""),
    ("    alloc_total -= len;", """    if (flags&ST_TRACKED) rt_used-=len;
    alloc_total -= len;"""),
    ("    if (flags & MEM_LAB_CODE)", """    if (flags & MEM_ST_PREFETCH)
    {
        /* Only while viewing with no pending work. Never trade shooting
         * memory or the last half MiB for a speculative image. */
        if (GetFreeMemForAllocateMemory()>size+512*1024+2048 &&
            GetMaxRegionForAllocateMemory()>size+2048) return 1;
        return -1;
    }
    if (flags & MEM_LAB_CODE)"""),
    ("            /* didn't work? */","""            if (flags&ST_TRACKED) ++studio_rt_denied;
            /* didn't work? */"""),
    ("    /* could not find an allocator (maybe out of memory?) */","""    if (flags&ST_TRACKED) ++studio_rt_denied;
    /* could not find an allocator (maybe out of memory?) */"""))

# 700D classic boot takes every byte of .bss from the much smaller
# DryOS malloc pool. This 9472-byte extension list has no direct users
# outside flexinfo.c. Keep its API and full capacity, instantiate once
# under its existing semaphore on the first info_add_item request.
edit("flexinfo.c",
    ("info_elem_t info_config_dynamic[FLEXINFO_DYNAMIC_ENTRIES];",
     '#include "mem.h"\nstatic info_elem_t *info_config_dynamic;'),
    ("        info_print_config(info_config_dynamic);",
     "        if (info_config_dynamic) info_print_config(info_config_dynamic);"),
    ("    /* init dynamic list */", """#ifdef FLEXINFO_DEVELOPER_MENU
    menu_add( "Prefs", info_menus, COUNT(info_menus) );
#endif
#ifdef FLEXINFO_XML_CONFIG
    info_load_config(FLEXINFO_DEFAULT_FILENAME);
#endif
}

static int studio_flex_list(void)
{
    if (info_config_dynamic) return 1;
    size_t bytes=sizeof(info_elem_t)*FLEXINFO_DYNAMIC_ENTRIES;
    info_config_dynamic=__mem_malloc(bytes,MEM_LAB_PIN,__FILE__,__LINE__);
    if (!info_config_dynamic) return 0;
    memset(info_config_dynamic,0,bytes);
    /* init dynamic list */"""),
    ("""#ifdef FLEXINFO_DEVELOPER_MENU    
    menu_add( "Prefs", info_menus, COUNT(info_menus) );
#endif

#ifdef FLEXINFO_XML_CONFIG
    info_load_config(FLEXINFO_DEFAULT_FILENAME);
#endif""","    return 1;"),
    ("    for(int pos = 1; pos < FLEXINFO_DYNAMIC_ENTRIES - 2; pos++)",
     """    if (!studio_flex_list())
    {
        give_semaphore(info_sem);
        return NULL;
    }
    for(int pos = 1; pos < FLEXINFO_DYNAMIC_ENTRIES - 2; pos++)"""))

# Per-task CPU readouts are optional and have a single writer (clock_task).
# Publish only after zeroing. Without memory keep the stack view available.
edit("tasks.c",
    ("static taskload_t tskmon_task_loads[TSKMON_MAX_TASKS];",'''#include "mem.h"
static taskload_t *volatile tskmon_task_loads;
static int studio_task_table(void)
{
    if (tskmon_task_loads) return 1;
    size_t size=sizeof(taskload_t)*TSKMON_MAX_TASKS;
    taskload_t *table=__mem_malloc(size,MEM_LAB_PIN,__FILE__,__LINE__);
    if (!table) return 0;
    memset(table,0,size);
    tskmon_task_loads=table;
    return 1;
}'''),
    ("        int cu = tskmon_update_loads(tskmon_task_loads);",
     "        if (!studio_task_table()) return;\n        int cu = tskmon_update_loads(tskmon_task_loads);"),
    ("        tskmon_update_loads(tskmon_task_loads);",
     "        if (studio_task_table()) tskmon_update_loads(tskmon_task_loads);"),
    ("            if(tasks_show_flags & 2)",
     "            if ((tasks_show_flags & 2) && tskmon_task_loads && task_id<TSKMON_MAX_TASKS)"))

edit("lab.inc",
    ('#include "events.inc"', '''#include "studio_runtime.h"
#include "events.inc"
static void rt_observe(void);
static int rt_can_develop(int commit);
static void rt_wait_worker(int commit,unsigned token);'''),
    ("return __mem_malloc((size+7)&~7u,MEM_LAB,__FILE__,__LINE__);",
     "return studio_rt_alloc(ST_RT_LAB,(size+7)&~7u,MEM_LAB);"),
    ("return __mem_malloc(JS_CHUNK_BYTES,MEM_LAB|MEM_DMA,__FILE__,__LINE__);",
     "return studio_rt_alloc(ST_RT_LAB,JS_CHUNK_BYTES,MEM_LAB|MEM_DMA);"),
    ("__mem_malloc(arena_bytes+8,MEM_LAB_PIN,__FILE__,__LINE__)",
     "studio_rt_alloc(ST_RT_LAB,arena_bytes+8,MEM_LAB_PIN)"),
    ("__mem_malloc(2*io.capacity,MEM_DMA|MEM_LAB_PIN,__FILE__,__LINE__)",
     "studio_rt_alloc(ST_RT_LAB,2*io.capacity,MEM_DMA|MEM_LAB_PIN)"),
    ("__mem_malloc(FILM_BIN_SIZE,MEM_LAB_PIN,__FILE__,__LINE__)",
     "studio_rt_alloc(ST_RT_LAB,FILM_BIN_SIZE,MEM_LAB_PIN)"),
    ("__mem_malloc(2*io->capacity,MEM_LAB|MEM_DMA,__FILE__,__LINE__)",
     "studio_rt_alloc(ST_RT_LAB,2*io->capacity,MEM_LAB|MEM_DMA)"),
    ("            lab_status(8);","            lab_signal(LAB_WORK);\n            lab_status(8);"),
    ("""        if (!lab_viewing && !lv && !lab_shooting && !LV_PAUSED && !sensor_cleaning && !RECORDING && !is_movie_mode() &&
            !lens_info.job_state && !get_halfshutter_pressed() && !is_intervalometer_running() &&
            (gui_state==GUISTATE_IDLE || (!commit && (menu_shown || PLAY_OR_QR_MODE)))) return 1;""",
      "        if (rt_can_develop(commit)) return 1;"),
    ("        msleep(80);","        rt_wait_worker(commit,token);"))
edit("cache.inc",("__mem_malloc(cap,MEM_LAB_PIN|MEM_DMA,__FILE__,__LINE__)",
                  "studio_rt_alloc(ST_RT_LAB,cap,MEM_LAB_PIN|MEM_DMA)"))
edit("pause.inc",
    ("""    return lab_viewing || lab_shooting || lens_info.job_state || get_halfshutter_pressed() ||
        lv || LV_PAUSED || sensor_cleaning || RECORDING || is_movie_mode() ||
        (gui_state!=GUISTATE_IDLE && !menu_shown && !PLAY_OR_QR_MODE) || is_intervalometer_running();""",
     "    return !rt_can_develop(0);"),
    ("        else msleep(40);","        else rt_wait_worker(0,token);"))
edit("lab_shot.inc",
     ("        lab_shooting=1;","        lab_shooting=1;\n        rt_observe();"),
     ("        lab_shooting=0;","        lab_shooting=0;\n        rt_observe();"))
edit("state-object.c",
     ("""        extern void studio_film_before_flip(void);
        extern void studio_dashboard_before_flip(void);
        studio_dashboard_before_flip();
        studio_film_before_flip();""",
     """        extern void studio_rt_before_flip(void);
        studio_rt_before_flip();"""))
edit("menu.c",
    ('#include "monitor.inc"', '#include "runtime.inc"\n#include "monitor.inc"'),
    ("void studio_host_changed(void)\n{","""static void rt_observe(void);
void studio_host_changed(void)
{
    rt_observe();"""),
    ("    menu_shown = 1;", "    menu_shown = 1;\n    rt_observe();"),
    ("    menu_shown = false;\n    int was_popup","    menu_shown = false;\n    rt_observe();\n    int was_popup"),
    ("    if (studio_popup_active()) { studio_popup_draw(); return; }", """    if (studio_popup_active()) { studio_popup_draw(); return; }
    int rt_internal=studio_menu_lcd && !lv && !EXT_MONITOR_CONNECTED;
    unsigned rt_epoch=studio_rt_epoch, rt_flips=studio_rt_flips;
    uint8_t *rt_page=rt_internal ? bmp_vram_raw() : 0;
    if (rt_internal && studio_rt_can(ST_RT_MENU) && !canon_gui_front_buffer_disabled())
        canon_gui_disable_front_buffer();"""),
    ("            if (menu_redraw_cancel || !menu_shown || studio_preview)", """            if (rt_internal && !studio_rt_commit(ST_RT_MENU,rt_epoch,rt_flips,rt_page))
            {
                if (menu_shown && studio_rt_can(ST_RT_MENU) &&
                    (rt_epoch!=studio_rt_epoch || rt_flips!=studio_rt_flips ||
                     !canon_gui_front_buffer_disabled())) menu_redraw();
                return;
            }
            if (menu_redraw_cancel || !menu_shown || studio_preview)"""))
edit("dashboard.inc",
    ('extern int studio_dashboard;', '#include "studio_runtime.h"\nextern int studio_dashboard;'),
    ("""    return studio_dashboard && ml_started && !studio_film_powering_off() &&
           DISPLAY_IS_ON && !EXT_MONITOR_CONNECTED && !lv && !LV_PAUSED &&
           gui_state == GUISTATE_IDLE && !CURRENT_GUI_MODE && !is_movie_mode() &&
           !gui_menu_shown() && !sensor_cleaning && !lens_info.job_state &&
           !dofpreview && !icu_uilock && !RECORDING && display_idle() && get_global_draw();""",
      """    return studio_rt_can(ST_RT_DASH) && !dofpreview && !icu_uilock &&
           display_idle() && get_global_draw();"""),
    ("    dash_paint_id = dash_flips;", """    unsigned epoch=studio_rt_epoch, flips=studio_rt_flips;
    dash_paint_id = dash_flips;"""),
    ("    int ok = dash_ready() && studio_front_held();", """    int ok = dash_ready() && studio_front_held() &&
             studio_rt_commit(ST_RT_DASH,epoch,flips,dash_output);"""))
edit("popups.inc",
    ("    unsigned session = pop_session, rev = pop_revision;", """    unsigned epoch=studio_rt_epoch, flips=studio_rt_flips;
    unsigned session = pop_session, rev = pop_revision;"""),
    ("    /* Compare rows to keep a stationary header stationary and repair a", """    if (!studio_rt_commit(ST_RT_POP,epoch,flips,dst))
    {
        if (pop_mode && !pop_closing && pop_safe() && studio_popup_host()) menu_redraw();
        return;
    }
    /* Compare rows to keep a stationary header stationary and repair a"""),
    ("            !studio_popup_host() || !canon_gui_front_buffer_disabled())) break;",
     """            !studio_popup_host() || !canon_gui_front_buffer_disabled() ||
            epoch!=studio_rt_epoch || flips!=studio_rt_flips))
        {
            ++studio_rt_drops;
            if (pop_mode && !pop_closing && pop_safe() && studio_popup_host()) menu_redraw();
            break;
        }"""))
edit("monitor.inc",
    ("static struct menu_entry studio_stats[];", """extern volatile unsigned studio_lv_frames,studio_lv_ms,studio_lv_status,studio_lv_fps10;
static struct menu_entry studio_stats[];"""),
    ("lab_wakes[1],lab_wakes[2]);break;", """lab_wakes[1],lab_wakes[2]);break;
        case 9:
        {
            unsigned fps=studio_lv_fps10;
            MENU_SET_VALUE("%d.%d / %d ms",fps/10,fps%10,studio_lv_ms);
            break;
        }
        case 10:MENU_SET_VALUE("%d / %d",studio_lv_frames,studio_lv_status);break;
        case 11:MENU_SET_VALUE("%d / %d",studio_rt_epoch,studio_rt_drops);break;
        case 12:MENU_SET_VALUE("%d KiB / %d",studio_rt_peak/1024,studio_rt_denied);break;"""),
    ('ST_STATS("Shot / job / view"),', '''ST_STATS("Shot / job / view"),
    ST_STATS("LV fps / cost"), ST_STATS("LV frames / state"),
    ST_STATS("LCD changes / drops"), ST_STATS("RAM peak / denied"),'''))
