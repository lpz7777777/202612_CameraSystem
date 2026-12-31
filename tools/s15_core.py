"""Apply the 700D callback and text changes to a fresh S14 build tree."""
from pathlib import Path
from shutil import copyfile

core = Path(__file__).resolve().parents[1] / "firmware/s15/core"
src = Path("src")
for name in ("zh_mask.inc", "cbr_index.inc"):
    copyfile(core / name, src / name)


def replace(text, before, after):
    if text.count(before) != 1:
        raise RuntimeError("Unexpected S14 source: " + before)
    return text.replace(before, after)


path = src / "zh_pack.inc"
s = path.read_text()
# Draw callers test zh_pack first. Make that pointer the publication step.
s = replace(s, "static uint8_t *zh_pack;", "static uint8_t * volatile zh_pack;")
s = replace(s, "    zh_pack = data;\n", "")
key = "    zh_glyphs = (const void *) (data + header->glyph_offset);"
s = replace(s, key, key + '\n    __asm__ volatile("" ::: "memory");\n    zh_pack = data;')
path.write_text(s)

path = src / "zh_render.inc"
s = path.read_text()
s = s[:s.index("static int draw_zh_glyph(")] + '#include "zh_mask.inc"\n\n' + s[s.index("static int utf8_line_width("):]
s = replace(s, "    if (!zh_pack || codepoint < 128) return 0;", """    if (codepoint < 128 || !zh_pack) return 0;
    /* A naturally aligned pointer is the complete cache entry. Glyphs
     * live for the entire boot. Concurrent replacements only cost a miss. */
    static const struct zh_glyph * volatile hot[64];
    unsigned slot = (codepoint ^ (codepoint >> 6)) & 63;
    const struct zh_glyph *hit = hot[slot];
    if (hit && hit->codepoint == codepoint) return hit;""")
s = replace(s, "if (codepoint == zh_glyphs[mid].codepoint) return &zh_glyphs[mid];",
            """if (codepoint == zh_glyphs[mid].codepoint)
        {
            const struct zh_glyph *found = &zh_glyphs[mid];
            hot[slot] = found;
            return found;
        }""")
s = replace(s, """        int char_width = utf8_char_width(rbf_font, codepoint);
        if (max_width && width + char_width > max_width) break;

        const struct zh_glyph *glyph = zh_find_glyph(codepoint);""", """        const struct zh_glyph *glyph = zh_find_glyph(codepoint);
        if (max_width)
        {
            int advance = glyph ? zh_glyph_advance(rbf_font, glyph)
                : rbf_char_width(rbf_font, codepoint < 0x100 ? codepoint : '?');
            if (width + advance > max_width) break;
        }""")
s = replace(s, "int result = requested_width ? requested_width : rbf_utf8_str_width(rbf_font, str);",
            "int result = requested_width;")
s = replace(s, "int content_width = utf8_line_width(rbf_font, str);",
            "int content_width = (fontspec & (FONT_ALIGN_MASK | FONT_ALIGN_FILL)) ? utf8_line_width(rbf_font, str) : 0;")
s = replace(s, "        draw_utf8_line(rbf_font, draw_x, y, str, fontspec, requested_width);",
            """        int drawn = draw_utf8_line(rbf_font, draw_x, y, str, fontspec, requested_width);
        if (!requested_width && drawn > result) result = drawn;""")
path.write_text(s)

path = src / "module.c"
s = path.read_text()
key = "static module_entry_t module_list[MODULE_COUNT_MAX];"
s = replace(s, key, key + '\n#include "cbr_index.inc"')
key = "    /* main loop, also wait until clean shutdown */"
s = replace(s, key, "    cbr_index_build();\n\n" + key)
key = "static void _module_unload_all(void)\n{"
s = replace(s, key, key + '\n    cbr_index_ready = 0;\n    __asm__ volatile("" ::: "memory");')
# The queue wakes immediately on offline string requests. No deinit or
# lockfile work is performed by this task on timeout or exit.
s = replace(s, "msg_queue_receive(module_mq, (struct event**)&msg, 200)",
            "msg_queue_receive(module_mq, (struct event**)&msg, 1000)")
for fn, kind in (("int FAST module_exec_cbr(", "type"),
                 ("int handle_module_keys(", "CBR_KEYPRESS"),
                 ("int module_display_filter_enabled(", "CBR_DISPLAY_FILTER"),
                 ("int module_display_filter_update(", "CBR_DISPLAY_FILTER")):
    start = s.index(fn)
    end = s.index("\n}", start)
    block = replace(s[start:end], "for(int mod = 0; mod < MODULE_COUNT_MAX; mod++)",
                    f"FOR_CBR_MODULES({kind})")
    # Some invalid module headers leave cbr non-NULL. Exclude failed
    # modules on the startup and extension fallback paths as well.
    block = replace(block, "if(module_list[mod].valid",
                    "if(module_list[mod].valid && !module_list[mod].error")
    s = s[:start] + block + s[end:]
path.write_text(s)
