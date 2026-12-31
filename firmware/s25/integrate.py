"""Reduce DryOS small-heap pressure on 700D. Thumb-1 only for selected internal,
non-ISR routines. Keep all boot, IRQ, scheduler and module interfaces in ARM."""
from pathlib import Path
def compact(file, start, end):
    p=Path('src')/file
    data=p.read_text()
    assert data.count(start)==1 and data.count(end)==1,(file,start,end)
    a=data.index(start);b=data.index(end,a)
    p.write_text(data[:a]+'\n#pragma GCC push_options\n#pragma GCC target("thumb")\n'+data[a:b]+'\n#pragma GCC pop_options\n'+data[b:])
compact('menu.c','static void menu_draw_icon(int x, int y, int type, intptr_t arg, int warn)\n{','#include "reclaim.inc"')
compact('menu.c','#include "monitor.inc"','#include "zh_menu.inc"')
compact('panel.inc','#include "themes.inc"','#include "iris.inc"')
compact('lab.inc','#include "pause.inc"','#include "recent.inc"')
compact('popups.inc','#include "popup_paint.inc"', 'extern int studio_popup_host(')


# Prevent ARM-only MRS/MSR sequences from being inlined into Thumb. The
# barrier also prevents the compiler moving shared accesses out of the pair.
p=Path('src/arm-mcr.h')
s=p.read_text()
for n in ['cli(void)','sei( uint32_t old_irq )']:
    k=s.index(n+'\n{')
    a=s.rindex('static inline ',0,k)
    s=s[:a]+'static S25_IRQ_ATTR '+s[a+14:]
s=s.replace('static S25_IRQ_ATTR uint32_t', '''#ifdef STUDIO_COMPACT
#define S25_IRQ_ATTR __attribute__((target("arm"),noinline,unused))
#else
#define S25_IRQ_ATTR inline
#endif
static S25_IRQ_ATTR uint32_t''')
p.write_text(s)
for f in ('menu.c','shoot.c'):
    p=Path('src')/f
    p.write_text('#define STUDIO_COMPACT 1\n'+p.read_text())
p=Path('src/menu.c')
s=p.read_text()
def before(k,txt):
    global s
    assert s.count(k)==1,k
    s=s.replace(k,txt+'\n'+k)
s=s.replace('studio_film_flips = (theme || (top && top->icon == ST_FILM))','studio_film_flips = (theme || (top && (top->icon == ST_FILM || (top->icon == ST_QUICK && submenu_level))))')
before('    /* Scrolling a control dial', '''    if (mode<2 && (entry->select==job_center_command || entry->select==scene_command ||
                   entry->select==favorite_toggle)) return;''')
before('            //DryosDebugMsg(0, 15, "err from queue,', '''            if (job_center_active() && !ml_shutdown_requested) menu_redraw();''')
before('    // on some cameras, scroll events may arrive grouped', '''    /* Preserve a physical burst as one operation; the original split
     * enqueues keys that could leak into another tab after a fast exit. */
    if (event->arg > 1 && !beta_should_warn() &&
        (event->param==BGMT_WHEEL_UP || event->param==BGMT_WHEEL_DOWN ||
         event->param==BGMT_WHEEL_LEFT || event->param==BGMT_WHEEL_RIGHT) &&
        shelf_handle_key(get_current_menu_or_submenu(),event->param,roll_data!=NULL,
                         MIN(255,event->arg)))
    {
        menu_damage=1;
        menu_redraw_full();
        return 0;
    }''')
s=s.replace('shelf_handle_key(menu, button_code, roll_data != NULL)','shelf_handle_key(menu, button_code, roll_data != NULL,1)')
before('    if (!studio_popup_active() && !studio_preview && studio_home && !junkie_mode)', '''    if (!studio_popup_active() && !studio_preview && !junkie_mode) reorder_quick();''')
p.write_text(s)


# Canon ABS symbols have no state tag. A short Thumb BL cannot change
# instruction set. Use BLX through a literal address for these declarations.
p=Path("src/dryos.h")
s=p.read_text()
for n in ("AcquireRecursiveLock","ReleaseRecursiveLock","take_semaphore","give_semaphore"):
    assert s.count(n+'(')==1,n
    s=s.replace(n+'(', '__attribute__((long_call)) '+n+'(')
p.write_text(s)
# The two dietlibc .S routines are NOTYPE and return via MOV PC,LR.
# Provide typed ARM implementations for the main executable only. Never
# alter the original bootloader's strlen.o or the card module binaries.
p=Path("src/menu.c")
with p.open("a") as f:
    f.write("""
__attribute__((noinline,optimize("no-tree-loop-distribute-patterns")))
size_t strlen(const char *s)
{
    const char *p=s;
    while (*p) ++p;
    return p-s;
}
__attribute__((noinline,optimize("no-tree-loop-distribute-patterns")))
char *strcpy(char *d,const char *s)
{
    char *p=d;
    while ((*p++=*s++)) {}
    return d;
}
""")
