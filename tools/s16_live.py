"""Add the S16 preview to the disposable 700D.115 source after S15a."""
from pathlib import Path
import shutil

project=Path(__file__).resolve().parents[1]
root=project/"firmware/s16/live"
src=Path("src")
for name,output in (("row.h","studio_lv_row.h"),("filter.inc","studio_lv_filter.inc"),
                    ("shared.inc","studio_lv_shared.inc")):
    shutil.copyfile(root/name,src/output)
pack=(project/"firmware/s10/experiments/looks.bin").read_bytes()
assert len(pack)==7690
h=2166136261
for b in pack:
    h=((h^b)*16777619)&0xffffffff
(src/"studio_lv_hash.h").write_text(f"#define STUDIO_LV_HASH 0x{h:08x}u\n")


def edit(name,old,new):
    p=src/name
    text=p.read_text()
    if text.count(old)!=1:
        raise RuntimeError((p,old,text.count(old)))
    p.write_text(text.replace(old,new))


edit("rbf_font.c","    fonts_loaded = 1;","    fonts_loaded = 1;\n    extern void studio_lv_reserve(void);\n    studio_lv_reserve();")
edit("surface.inc","static void dash_prepare(void)",'#include "studio_lv_shared.inc"\nstatic void dash_prepare(void)')
edit("surface.inc","    if (tried) return;","    if (tried || slv_canvas) return;")
edit("studio_tools.inc",'    { .name="Menu design",','''    { .name="LV film color", .priv=&studio_lv_color, .max=1, .icon_type=IT_BOOL,
      .help="Preview film tones on the LCD. Photo mode 1x only." },
    { .name="Menu design",''')

# During an unconfirmed dial action the saved stock may refer to the
# previous style or be deliberately invalid. Render the new stock only
# after the existing worker verifies its Picture Style and WB properties.
edit("film_lv.inc","static volatile int film_lv_chosen;",'''static volatile int film_lv_chosen;
static volatile int studio_lv_applied;
static CONFIG_INT("studio.film.color",studio_lv_color,1);
int studio_lv_dialog(void)
{
    return studio_lv_color &&
        (studio_film_busy==FILM_LIVE ? studio_preview_ready() && film_lv_action<FILM_CANCEL :
         !studio_film_busy && !gui_menu_shown() && gui_state==GUISTATE_IDLE && CURRENT_GUI_MODE<=3);
}
int studio_lv_stock(void)
{
    if (!studio_lv_dialog() || studio_film_blocked()) return 0;
    if (studio_film_busy==FILM_LIVE && film_lv_chosen)
    {
        int id=studio_lv_applied;
        return id>0 && id<COUNT(studio_film_stock) && id==film_lv_requested &&
               studio_film_matches(studio_film_target(id)) ? id : 0;
    }
    return studio_film_current_id();
}''')
edit("film_lv.inc","            applied = id;","            studio_lv_applied = applied = id;")
edit("film_lv.inc","    film_lv_action = FILM_BROWSE;","    studio_lv_applied=0;\n    film_lv_action = FILM_BROWSE;")
edit("s4_lv_hud.inc","/* Only the HUD. Canon renders the preview itself using the confirmed settings. */",
     "/* HUD labels reflect the last frame actually handed to the LCD. */\nextern volatile int studio_lv_shown;")
edit("s4_lv_hud.inc","            st_text(studio_film_lv_status(),476,57,171,FONT_MED,ST_ACCENT,ST_INK,1);",
'''            st_text(studio_film_lv_status(),476,57,171,FONT_MED,ST_ACCENT,ST_INK,1);
            if (id)
            {
                int showing=studio_lv_color && id==studio_lv_shown;
                bmp_fill(ST_INK,588,95,74,30);
                st_text(showing?"LV+":"BASE",596,92,58,FONT_MED,showing?ST_ACCENT:ST_TEXT,ST_INK,1);
            }
            else bmp_fill(COLOR_EMPTY,588,95,74,30);''')
edit("tweaks.c","// type 1 filters: compute histogram on filtered image",
     '#include "studio_lv_filter.inc"\n\n// type 1 filters: compute histogram on filtered image')
edit("tweaks.c","    if (!display_filter_buffer) return CBR_RET_CONTINUE;",
     "    if (slv_vsync()) return CBR_RET_STOP;\n    if (!display_filter_buffer) return CBR_RET_CONTINUE;")

# The existing high-priority overlay task never waits for our code while
# half-pressed. Process the transparent film selector during its idle loop.
edit("zebra.c","static void\nlivev_hipriority_task( void* unused )",
     "extern int studio_lv_step(int zoom);\nstatic void\nlivev_hipriority_task( void* unused )")
edit("zebra.c","            while (clearscreen == 1 && (get_halfshutter_pressed() || dofpreview)) msleep(100);",
     "            studio_lv_step(1);\n            while (clearscreen == 1 && (get_halfshutter_pressed() || dofpreview)) msleep(100);")
edit("zebra.c","                while (!zebra_should_run()) \n                {\n                    msleep(100);",
'''                while (!zebra_should_run()) 
                {
                    msleep(studio_lv_step(should_draw_zoom_overlay()) ? 20 : 100);''')
edit("zebra.c","        _lv_vsync(mz);\n        guess_fastrefresh_direction();",
     "        _lv_vsync(mz);\n        guess_fastrefresh_direction();\n        studio_lv_step(mz);")
edit("vram.c","static inline void * get_yuv422buffer(int offset)\n{",
'''extern uintptr_t studio_lv_original(void);
static inline void * get_yuv422buffer(int offset)
{
    uintptr_t canon=studio_lv_original();
    if (canon) return CACHEABLE(canon);''')
