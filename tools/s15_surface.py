"""Apply Studio's S15 display and graphics memory changes after S14.

Retains the S9 card resources, S10 popup painter and 700D hand-off rules.
Only patch the fresh build tree once. Refuse unrelated source versions.
"""
from pathlib import Path
import re

src = Path("src")
extra = Path(__file__).resolve().parents[1] / "firmware/s15/graphics"


def change(name, *edits):
    path = src / name
    text = path.read_text()
    for anchor, replacement, *count in edits:
        if text.count(anchor) != (count[0] if count else 1):
            raise ValueError(f"{name}: expected integration point {anchor!r}")
        text = text.replace(anchor, replacement)
    path.write_text(text)


def chunk(name, a, b):
    text = (src/name).read_text()
    return text[text.index(a):text.index(b, text.index(a))]


meta = (src/"panel_meta.h").read_text()
offsets = list(map(int,re.search(r"panel_offsets\[\] = \{([^}]+)",meta).group(1).split(",")))
assert len(offsets)==24 and len(set(offsets[1:12]))==1
prefix = "".join(f"#define ART_{name} {offsets[i]}u\n" for name,i in zip(("C","E","FACE"),(11,22,23)))
(src/"themes.inc").write_text(prefix+(extra/"themes.inc").read_text())
for inc in ("dirty.inc","reclaim.inc"):
    (src/inc).write_bytes((extra/inc).read_bytes())

old_art = chunk("panel.inc", "/* Loaded once by", "static int panel_selected")
old_boxes = chunk("panel.inc","struct panel_region {", "static void panel_paint_cell")
fmt = chunk("panel.inc","    char shots[10];", "    panel_type(19,roll?")
count_c = '        panel_type(321,15,72,21,-1,COLOR_WHITE,bg,shots);'
count_ae = '    panel_type(blue?565:585,13,blue?85:65,24,0,COLOR_WHITE,bg,shots);'
header='static void panel_header(const struct dash_data *d)'
change("panel.inc",
       (old_art,'#include "themes.inc"\n\n'),
       ("theme <= PANEL_RIDGE ? theme", "theme <= PANEL_RIDGE && panel_art[theme] ? theme"),
       ("""    const uint8_t *p = panel_data + panel_offsets[index];
    const uint8_t *end = panel_data + panel_offsets[index+1];""",
        """    int group = index < 11 ? PANEL_IRIS : index < 22 ? PANEL_ROLL : PANEL_RIDGE;
    if (!panel_art[group]) return;
    unsigned base = group == PANEL_IRIS ? 0 : group == PANEL_ROLL ? ART_C : ART_E;
    const uint8_t *p = panel_art[group] + (panel_offsets[index]-base);
    const uint8_t *end = panel_art[group] + (panel_offsets[index+1]-base);"""),
       ("panel_data + face[c].offset;", "panel_data + (face[c].offset - ART_FACE);"),
       (fmt,""),
       (count_c,"        panel_remaining(d,roll,blue,bg);"),
       (count_ae,"    panel_remaining(d,roll,blue,bg);"),
       (header, "static void panel_remaining(const struct dash_data *d,int roll,int blue,int bg)\n{\n" +
        fmt + "    if (roll)\n" +count_c+"\n    else\n    "+count_ae+"\n}\n\n"+header),
       (old_boxes,'struct panel_region { short x,y,w,h; };\n#include "dirty.inc"\n\n'),
       ("    if (field==3) { panel_ev(d); return; }", """    if (field>=PN_TITLE) { panel_partial(d,field,box); return; }
    if (field==3) { panel_ev(d); return; }"""),
       ("    for (int i=0; i<4; ++i) if (full || (bits & (1u<<i))) panel_paint_cell(d,i);",
        """    /* Full render painted the rest above. Only walk the active bits. */
    if (full) bits=15;
    for (int i=0; bits; ++i,bits>>=1) if (bits&1) panel_paint_cell(d,i);"""),
       ("    for (int i=0; i<4; ++i)\n    {\n        if (!(changed & (1u<<i)))",
        "    for (int i=0; changed; ++i,changed>>=1)\n    {\n        if (!(changed&1))"))
change("iris.inc",
       ("if (!panel_data || x < 0", "if (!panel_data || !panel_art[PANEL_IRIS] || x < 0"),
       ("    const uint8_t *uv = panel_data + IRIS_POLAR;",
        "    const uint8_t *uv = panel_art[PANEL_IRIS]+ART_C;"),
       ("panel_data + IRIS_", "panel_art[PANEL_IRIS]+ART_C + IRIS_",4),
       ("+ IRIS_PHASE + 256*index;", "+ (IRIS_PHASE-IRIS_POLAR) + 256*index;"),
       *[(f"+ IRIS_{k};", f"+ (IRIS_{k}-IRIS_POLAR);") for k in ("TONES","CURVE","ARC")])

# On the dashboard, count successful transactions, including full damage
# repair, but never count frames cancelled by Canon changing pages.
change("surface.inc",
       ("static volatile unsigned dash_dial_budget;", """static volatile unsigned dash_dial_budget;
static volatile unsigned dash_dial_seq;
volatile unsigned studio_paint_full, studio_paint_part, studio_paint_ms, studio_paint_px;
volatile unsigned studio_dial_ms=~0u;
static unsigned dash_pixels;"""),
       ("    if (!dash_source || !dash_output) return 0;", """    if (!dash_source || !dash_output) return 0;
    dash_pixels+=w*h;"""))
change("dashboard.inc",
       ("        dash_dial_budget = 2;", "        dash_dial_budget = 2;\n        dash_dial_seq++;"),
       ("        struct dash_data fixed = d;", """        if (d.theme)
        {
            full=d.theme!=last.theme || d.lang!=last.lang || d.mode!=last.mode;
            if (!full) changed|=panel_dirty(&d,&last);
        }
        else
        {
            struct dash_data fixed = d;"""),
       *[("        "+line, "            "+line) for line in ("fixed.tv = last.tv;", "fixed.av = last.av;",
            "fixed.iso = last.iso;", "fixed.ae = last.ae;", "full = memcmp(&fixed, &last, sizeof(last)) != 0;")],
       ("        if (!full && !changed) return 1;", """        }
        if (!full && !changed) return 1;"""),
       ("    dash_refresh = 0;", """    static unsigned measured;
    unsigned seq=dash_dial_seq, dial=dash_dial_time;
    unsigned start=get_ms_clock();
    dash_pixels=0;
    dash_refresh = 0;"""),
       ("    last = d;\n    dash_committed = 1;", """    last = d;
    dash_committed = 1;
    unsigned stop=get_ms_clock();
    studio_paint_ms=stop-start;
    studio_paint_px=dash_pixels;
    if (full) ++studio_paint_full;
    else ++studio_paint_part;
    if ((changed & 15) && seq!=measured && seq==dash_dial_seq)
    {
        measured=seq;
        if (stop-dial<1000U) studio_dial_ms=stop-dial;
    }"""))

change("studio_ui.inc",
       ("static uint8_t *roll_data;", "static volatile int studio_art_loading;\nstatic uint8_t *roll_data;"))
change("shelf.inc",
       ("    uint8_t *cache=malloc(ROLL_SIZE);",
        """    unsigned flags=studio_art_loading ? MEM_LAB_PIN : 0;
    uint8_t *cache=__mem_malloc(ROLL_SIZE,flags,__FILE__,__LINE__);"""),
       ("    uint8_t *io=fio_malloc(32768);",
        "    uint8_t *io=__mem_malloc(32768,flags|MEM_DMA,__FILE__,__LINE__);"))
change("menu.c",
       ('#include "studio_ui.inc"', '#include "studio_ui.inc"\n#include "reclaim.inc"'),
       ("            if (!menu_redraw_blocked)\n            {\n                menu_redraw_do();",
        """            if (!menu_redraw_blocked)
            {
                studio_menu_art();
                if (!menu_shown || ml_shutdown_requested) continue;
                if (get_halfshutter_pressed()) { gui_stop_menu(); continue; }
                menu_redraw_do();"""),
       ("    shelf_reset();\n    // start in my menu", "    studio_art_attempted=0;\n    shelf_reset();\n    // start in my menu"))
