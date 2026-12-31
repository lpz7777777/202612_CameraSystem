# SPDX-License-Identifier: GPL-2.0-or-later
"""S18 on top of S16 runtime + live (before any gallery layer).
Run only in a fresh 700D.115 build tree. All edits check the upstream shape.
"""
from pathlib import Path

def source(name):
    global path, code
    path = Path("src", name)
    code = path.read_text()

def edit(old, new="", count=1):
    global code
    if code.count(old) != count:
        raise RuntimeError(f"{path}: expected {count} instances of {old!r}")
    code = code.replace(old, new)

def block(first, after, new=""):
    start = code.index(first)
    edit(code[start:code.index(after, start+len(first))], new)

def save():
    for mark in ("studio_lab_play_event", "studio_view_", "lab_viewing", "lab_safe",
                 "ST_RT_VIEW", "ST_RT_PRELOAD", "MEM_ST_PREFETCH", "LAB_VIEW",
                 "lab_cache", "pview_", "lab_play_saved", "lab_wakes[2]"):
        if mark in code:
            raise RuntimeError(f"{path}: stale viewer dependency {mark}")
    path.write_text(code)

# Give the real key to the existing ML + Canon event chain. No synthetic
# second key, playback request, image-quality property or DCF index changes.
for name, mark, n in (("gui-common.c", "studio_lab_play_event", 2),
                      ("dashboard.inc", "studio_view_", 4),
                      ("studio_lv_shared.inc", "studio_view_take", 1)):
    source(name)
    lines = [line for line in code.splitlines(True) if mark in line]
    if len(lines) != n:
        raise RuntimeError(f"{path}: unexpected {mark} hook count")
    for line in lines:
        edit(line)
    save()

source("studio_runtime.h")
edit("ST_RT_LIVE, ST_RT_VIEW,", "ST_RT_LIVE,")
edit("ST_RT_LAB, ST_RT_PRELOAD,", "ST_RT_LAB,")
save()
source("mem.c")
block("    if (flags & MEM_ST_PREFETCH)", "    if (flags & MEM_LAB_CODE)")
save()
source("mem.h")
block("#define MEM_ST_PREFETCH ", "#define MEM_LAB_CODE ")
save()
source("events.inc")
edit("LAB_WORK, LAB_VIEW, LAB_SIGNALS", "LAB_WORK, LAB_SIGNALS")
edit("which==LAB_VIEW?40u:60u", "60u")
save()
source("runtime.inc")
block("    if (lab_viewing &&", "    if (lv && lv_dispsize")
edit("    return !lab_stopping() && !lab_viewing && !lv", """    if (commit && (PLAY_OR_QR_MODE || CURRENT_GUI_MODE==GUIMODE_PLAY ||
                   menu_shown || studio_menu_opening)) return 0;
    return !lab_stopping() && !lv""")
block("    if (role==ST_RT_VIEW || role==ST_RT_PRELOAD)", "    return studio_rt_owner()==role;")
edit(" (!!lab_viewing<<7) |")
edit("    if (lab_viewing) lab_signal(LAB_VIEW);\n")
edit("    if (lab_viewing) return;\n")
edit(" || role==ST_RT_PRELOAD")
edit("        if (role==ST_RT_PRELOAD) flags|=MEM_ST_PREFETCH;\n")
block("    else if (role==ST_RT_VIEW)", "    else if (role!=ST_RT_LAB")
save()

source("pause.inc")
block("static int lab_play_ready(void)", "static int lab_yield_needed(void)")
edit("!lab_viewing && ")
for value in ("1", "0"):
    edit("    lab_safe="+value+";\n")
    edit(";lab_safe="+value+";", ";")
save()

source("lab.inc")
for header in ("lcd", "cache", "play"):
    edit(f'#include "{header}.inc"\n')
edit(",pview_total;",";")
edit("lab_viewing,lab_safe,")
block("struct lab_cache;", "static char lab_output")
edit('rbf_translate("Saved copy")', 'rbf_translate(lab_diag.paired?"JPEG saved. PLAY may show RAW":"Saved copy")')
edit(",headsum;", ";")
edit("    if (!io->written && len>=1024) io->headsum=lab_sum(2166136261u,src,1024);\n")
# Recheck even after a playback / shutter transition in the last read.
# Don't yield between the two renames. Retain recovery of the original.
block("    lab_wait=3;", "    FIO_RenameFile(j->path,backup);", """    if (!valid) return 7;
    for (;;)
    {
        lab_wait=3;
        if (!lab_pause(j->token,1) || !studio_lab_auto) return 7;
        lab_wait=0;
        if (lab_exists(backup)) return lab_failed(75,7);
        int same=lab_sized(j->path,size) && lab_sized(tmp,bytes) && lab_same_photo(j);
        if (lab_abort(j->token) || !studio_lab_auto) return 7;
        if (!rt_can_develop(1)) continue;
        if (!same) return 7;
        break;
    }
""")
block("    void (*palette)", "    __typeof__(&film_workspace) workspace;")
block("    BIND_JPEG(preview_open,", "    BIND_JPEG(workspace,")
block("    lab_jpeg.palette=", "    module_unload(handle);")
edit("!lab_jpeg.palette || !lab_jpeg.bitmap || ")
edit("!lab_jpeg.screen || !lab_jpeg.preview_open || ")
edit("    lab_safe=1;\n", count=2)
edit("    lab_safe=0;\n")
edit("lab_safe=1;lab_paused=0;", "lab_paused=0;")
edit("    struct lab_cache cache={0};\n")
edit("    if (!j->manual && w==5184 && h==3456) lab_cache_open(&cache,j);\n")
block("            if (cache.fp && !(row&7))", "        }\n        unsigned now=")
edit("    lab_cache_end(&cache,io.headsum);\n")
edit("    if (status!=3) lab_cache_drop(&cache);\n")
# Query the companion name only after a successful auto job. No CR2 open.
block("        lab_diag.ready=cache.ready;", "        snprintf(lab_output,", """        if (!j->manual && !lab_abort(j->token) && strlen(j->path)==29)
        {
            char raw_path[32];
            memcpy(raw_path,j->path,25);
            memcpy(raw_path+25,".CR2",5);
            lab_diag.paired=!!lab_exists(raw_path);
        }
""")
save()

source("lab_errors.inc")
edit("enc,cache,check,publish,ready;", "enc,check,publish,paired;")
edit("S15.LOG", "S18.LOG")
edit("S15 %s", "S18 %s")
edit(" pv=%d ", " paired=%d ")
edit(" cache=%d")
edit("lab_diag.ready", "lab_diag.paired")
edit("lab_diag.cache/1000,")
edit("wake=%d/%d/%d", "wake=%d/%d")
edit(",lab_wakes[2]")
save()

source("monitor.inc")
edit("pview_hits,pview_fallbacks,pview_ms", "lab_diag.rd/1024,lab_diag.wr/1024,lab_diag.publish")
edit("lab_wakes[2]", "(unsigned)(lab_tail-lab_head)")
edit('"Cache / JPEG"', '"Read/write KiB / publish"')
edit('"Shot / job / view"', '"Shot / job / queue"')
save()
