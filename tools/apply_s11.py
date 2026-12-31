"""S11 post-shot development. Only called on a fresh S10 source tree."""
from pathlib import Path
import shutil

src = Path("src")
root = Path(__file__).resolve().parents[1] / "firmware/s11"
for f in ("lab.inc", "lab_shot.inc", "review.inc", "color/color.h", "color/constants.h", "jpeg/jstream.h"):
    shutil.copyfile(root / f, src / Path(f).name)
shutil.copyfile(root / "color/color.c", src / "lab_color.c")
codec=Path("platform/700D.115/build/jstream.o").read_bytes()
fingerprint=2166136261
for v in codec:
    fingerprint=((fingerprint^v)*16777619)&0xffffffff
(src/"lab_codec.h").write_text(f"#define LAB_CODEC_BYTES {len(codec)}u\n#define LAB_CODEC_HASH {fingerprint}u\n")
for n in range(1,11):
    data=(root/f"color/pack/{n:02}.BIN").read_bytes()
    if len(data)!=215686 or data[:8]!=bytes([83,49,49,70,1,64,33,n]):
        raise ValueError(n)

def change(name, *edits):
    path = src / name
    data = path.read_text()
    for a,b in edits:
        if data.count(a)!=1:
            raise ValueError(f"{name}: {a!r} found {data.count(a)} times")
        data=data.replace(a,b)
    path.write_text(data)

change("../platform/Makefile",("ML_OBJS += $(ML_SRC_OBJS)","ML_OBJS += $(ML_SRC_OBJS)\nML_OBJS += $(BUILD_DIR)/lab_color.o"))
change("mem.h",("#define MEM_DMA       1", "#define MEM_LAB       8 /* no SRM or relaxed limits */\n#define MEM_DMA       1"))
change("mem.c",("    int needs_dma = (flags & MEM_DMA) ? 1 : 0;", """    int needs_dma = (flags & MEM_DMA) ? 1 : 0;
    if (flags & MEM_LAB)
    {
        /* No SRM or last-resort allocation. Bound temporary photo buffers for
         * development. These checks run under the ML allocator semaphore. */
        if (!needs_dma && size < 256*1024 && GetFreeMemForMalloc() > size + 512*1024)
            return 0;
        if (GetFreeMemForAllocateMemory() > size + 1536*1024 + 4096 &&
            GetMaxRegionForAllocateMemory() > size + 4096) return 1;
        if (size <= 1048000 && GetFreeMemForMalloc() > 16*1024 &&
            _shoot_get_free_space()>size+1024) return 2;
        return -1;
    }"""),("if (!ptr && allocators[allocator_index].try_next_allocator)", "if (!ptr && !(flags & MEM_LAB) && allocators[allocator_index].try_next_allocator)"))
change("lens.c",("    lens_info.job_state = state;", """    lens_info.job_state = state;
    extern void studio_lab_job(unsigned);
    studio_lab_job(state);"""))
change("zebra.c",("    bmp_draw_request_stop(); // abort drawing any slow cropmarks", """    extern void studio_lab_gui(unsigned);
    studio_lab_gui(buf[0]);
    bmp_draw_request_stop(); // abort drawing any slow cropmarks"""))
anchor="    if (button_code == BGMT_INFO && !IS_FAKE(event) && menu &&"
change("menu.c",('#include "film.inc"', '#include "film.inc"\n#include "lab.inc"'),
       (anchor,"""    if ((button_code==BGMT_PRESS_ZOOM_IN || button_code==BGMT_PRESS_ZOOM_OUT) &&
        !IS_FAKE(event) && menu && menu->icon==ST_FILM && studio_style &&
        !customize_mode && !junkie_mode && !SUBMENU_OR_EDIT &&
        !menu_lv_transparent_mode && !menu_help_active)
    {
        struct menu_entry *e=get_selected_menu_entry(menu);
        if (e && e->select==studio_film_select && (uintptr_t)e->priv)
        {
            lab_key((unsigned)(uintptr_t)e->priv,button_code==BGMT_PRESS_ZOOM_IN);
            return 0;
        }
    }
"""+anchor))
change("studio_tools.inc",('    { .name="Opening page"', '    { .name="Opening page"'),
       ('"Choose where the trash button opens Magic Lantern." },','''"Choose where the trash button opens Magic Lantern." },
    { .name="Film JPEG development", .priv=&studio_lab_auto, .max=1, .icon_type=IT_BOOL,
      .help="Back up and develop newly captured JPEGs." },'''))
change("shelf.inc",('        int slot = studio_slot(id);','''        int slot = studio_slot(id);
        shelf_center("+ Develop",68,324,130,FONT_MED,ST_TEXT,ST_INK);
        shelf_center(lab_busy()?"- Cancel":studio_lab_auto?"- Auto ON":"- Auto OFF",
                     68,353,131,FONT_MED,ST_ACCENT,ST_INK);'''),
       ('    if (warn) note=info.warning;', '''    char progress[96];
    const char *labmsg=lab_note(progress,sizeof(progress));
    if (warn) note=info.warning;
    if (labmsg && id) { note=labmsg; warn=1; }'''),
       ('            st_footer(e,&info,pos,total);','''            char progress[96];
            const char *msg=lab_note(progress,sizeof(progress));
            if (id && (msg || !info.warning[0]))
                snprintf(info.warning,MENU_MAX_WARNING_LEN,"%s",msg?msg:
                    studio_lab_auto?"Auto on. + Develop, - Auto off":"Auto off. + Develop, - Auto on");
            st_footer(e,&info,pos,total);'''))

change("dashboard.inc",('extern const char *studio_film_current(void);','extern const char *studio_film_current(void);\nextern int studio_lab_badge(void);'),
       ('    int theme, focus_mode;', '    int theme, focus_mode, lab;'),
       ('        panel_selected(), af_mode', '        panel_selected(), af_mode, studio_lab_badge()'))
change("panel.inc",('    if (panel_stock(d)<10) panel_type(x,y,limit,h,0,color,bg,d->film);', """    if (d->lab)
    {
        char text[20];
        if (d->lab==1) snprintf(text,sizeof(text),"LUT ...");
        else if (d->lab<=22) snprintf(text,sizeof(text),"LUT %d%%",(d->lab-2)*5);
        else snprintf(text,sizeof(text),"%s",d->lab==23?"LUT OK":d->lab==24?"LUT STOP":"LUT ERR");
        panel_label(x,y+h/2,limit,0,d->lab==25?COLOR_ORANGE:
            d->theme==PANEL_RIDGE?PN_ICE:COLOR_YELLOW,text);
    }
    else if (panel_stock(d)<10) panel_type(x,y,limit,h,0,color,bg,d->film);"""))
