"""Studio S15. Apply after the core and surface changes to the fresh S14 tree."""
from pathlib import Path
import shutil

src=Path("src")
root=Path(__file__).resolve().parents[1]/"firmware/s15"
for path in root.glob("*.inc"):
    if not path.name.startswith("surface"):
        shutil.copyfile(path,src/path.name)

def edit(name,old,new):
    p=src/name
    text=p.read_text()
    if text.count(old)!=1:
        raise ValueError((name,old,text.count(old)))
    p.write_text(text.replace(old,new))

edit("film.inc","\n    studio_film_busy = FILM_IDLE;", "\n    studio_film_busy = FILM_IDLE;\n    extern void studio_capture_wake(void);\n    studio_capture_wake();")
edit("menu.c",'#include "lab.inc"', '#include "lab.inc"\n#include "monitor.inc"')
edit("menu.c",'    menu_add("Tools", studio_tools, COUNT(studio_tools));',
     '    menu_add("Tools", studio_tools, COUNT(studio_tools));\n    menu_add("Debug", studio_perf, COUNT(studio_perf));')
# Sample the already running scheduler counters. Do not zero or reschedule
# the native Show CPU usage / Show tasks tracker.
edit("tskmon.c","// returns CPU usage (percentage*10)", """
static unsigned studio_cpu_epoch,studio_idle_known;
int studio_cpu_sample(void)
{
    static unsigned last_ticks,last_idle,last_reset;
    static int value=-1;
    unsigned flags=cli();
    unsigned ticks=tskmon_total_runtime;
    unsigned idle=studio_idle_known ? tskmon_task_runtimes[tskmon_idle_task_id]:0;
    if (tskmon_powermgr_task_id && tskmon_powermgr_task_id!=tskmon_idle_task_id)
        idle+=tskmon_task_runtimes[tskmon_powermgr_task_id];
    unsigned epoch=studio_cpu_epoch;
    sei(flags);
    if (last_reset!=epoch || !last_ticks || ticks<last_ticks) value=-1;
    else if (ticks-last_ticks<200000) return value;
    else
    {
        unsigned dt=ticks-last_ticks,di=idle-last_idle;
        value=(di<=dt && (studio_idle_known || tskmon_powermgr_task_id)) ? (int)(((uint64_t)(dt-di)*100)/dt):-1;
    }
    last_ticks=ticks;last_idle=idle;last_reset=epoch;
    return value;
}
// returns CPU usage (percentage*10)""")
edit("tskmon.c","    /* and clear old data */","    ++studio_cpu_epoch;\n    /* and clear old data */")
edit("tskmon.c",'if(tskmon_idle_task_id == 0 && !strcmp(task->name, "idle"))',
     'if(!studio_idle_known && !strcmp(task->name, "idle"))')
edit("tskmon.c","        tskmon_idle_task_id = task->taskId & (TSKMON_MAX_TASKS-1);",
     "        tskmon_idle_task_id = task->taskId & (TSKMON_MAX_TASKS-1);\n        studio_idle_known=1;")
edit("tskmon.c","    tskmon_idle_task_id = 0;", "    tskmon_idle_task_id = 0;\n    studio_idle_known=0;")

# The two private vectors are writable lists, not exported as module ABI.
# Build identical entries from one template after allocator initialization.
# Keep every linked row live for the whole run. No module sees a new address mid-run.
def template(name,decl,macro,count,vector,init):
    text=(src/name).read_text()
    i=text.index(decl)
    j=text.index("\n};",i)+3
    old=text[i:j]
    assert old.count(macro)==count
    edit(name,old,vector)
    edit(name,init[0],init[1])

edit("module.c","static struct menu_entry module_menu[];",'#include "mem.h"\nstatic struct menu_entry *module_menu;')
template("module.c","static struct menu_entry module_menu[] = {","MODULE_ENTRY(",64,
    "static const struct menu_entry module_first[] = { MODULE_ENTRY(0) };",
    ('    menu_add("Modules", module_menu, COUNT(module_menu));', """
    /* Prefer the non-photo heap. All slots remain linked for
     * the lifetime of ML, exactly as in the statically initialized table. */
    module_menu=__mem_malloc(sizeof(*module_menu)*MODULE_COUNT_MAX,MEM_LAB_PIN,__FILE__,__LINE__);
    if (!module_menu) module_menu=malloc(sizeof(*module_menu)*MODULE_COUNT_MAX);
    if (module_menu)
    {
        for (int i=0;i<MODULE_COUNT_MAX;i++)
        {
            module_menu[i]=module_first[0];
            module_menu[i].priv=(void *)i;
        }
        menu_add("Modules",module_menu,MODULE_COUNT_MAX);
    }"""))
edit("module.c","    struct menu_entry *entry = module_menu;","    struct menu_entry *entry = module_menu;\n    if (!entry) return;")
template("menu.c","static struct menu_entry mod_menu_placeholders[] = {","MY_MENU_ENTRY",50,
    """static struct menu_entry *mod_menu_placeholders;
static const struct menu_entry mod_first[] = { MY_MENU_ENTRY };
enum { ST_MODIFIED_ROWS=50 };""",
    ('    menu_add(MOD_MENU_NAME, mod_menu_placeholders, COUNT(mod_menu_placeholders));',"""
    unsigned size=ST_MODIFIED_ROWS*sizeof(*mod_menu_placeholders);
    mod_menu_placeholders=__mem_malloc(size,MEM_LAB_PIN,__FILE__,__LINE__);
    if (!mod_menu_placeholders) mod_menu_placeholders=malloc(size);
    if (mod_menu_placeholders)
    {
        for (unsigned i=0;i<ST_MODIFIED_ROWS;i++) mod_menu_placeholders[i]=mod_first[0];
        menu_add(MOD_MENU_NAME,mod_menu_placeholders,ST_MODIFIED_ROWS);
    }"""))
edit("menu.c","static int mod_menu_rebuild()\n{","static int mod_menu_rebuild()\n{\n    if (!mod_menu_placeholders) return 0;")
p=src/"menu.c"
s=p.read_text()
assert s.count("COUNT(mod_menu_placeholders)")==2
p.write_text(s.replace("COUNT(mod_menu_placeholders)","ST_MODIFIED_ROWS"))
# Canon vsnprintf advances the argument after %% on this body.
# Pass a literal string when another conversion follows the percent sign.
edit("panel.inc",'"%d%% +%d",(code-2)*5,count-1','"%d%s +%d",(code-2)*5,"%",count-1')
