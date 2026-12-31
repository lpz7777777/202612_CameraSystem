#!/usr/bin/env python3
"""S16 guest playback through an instrumented, private UYVY display page.

Same album, MPU and input checks as s16_gallery.py. Only the guest test
tree and QEMU FAT are modified. There are no simulated shot events, no
writes to a physical display pointer, and no changes to the release build.
"""
import argparse
import os
from pathlib import Path
import tempfile

import s15_auto as q
import s16_gallery as gallery
from elftools.elf.elffile import ELFFile

SCREEN = r"""
/* The body is emulated. Do not borrow a real LCD or capture page. */
volatile int qtest_stage, qtest_free, qtest_cluster;
static void qtest_screen(void *unused)
{
    while (lab_stopping() || !DISPLAY_STATEOBJ || !DISPLAY_IS_ON) msleep(100);
    qtest_stage=1;
    void *p=__mem_malloc(QR_WORDS*4+128,MEM_TEMPORARY|MEM_DMA,__FILE__,__LINE__);
    if (!p) {qtest_stage=31;return;}
    memset(UNCACHEABLE(p),0x59,QR_WORDS*4+128);
    v_screen=(uintptr_t)p+64;
    v_base=v_current=qr_digest(UNCACHEABLE(v_screen));
    qtest_stage=2;
    qtest_free=GetFreeMemForAllocateMemory();
    qtest_cluster=studio_lab_max_region();
}
TASK_CREATE("qtest_screen",qtest_screen,0,0x1d,0x3000);
"""

VIEW = r"""
volatile unsigned v_screen,v_base,v_current,v_swaps,v_bad,v_seen,v_restores,v_missing;
static uintptr_t v_page(void)
{
    return v_missing ? 0 : (uintptr_t)v_screen;
}
/* Inspect red zones and the full 36x24 overscan border after every swap.
 * The final native image must match every word, not just a checksum. */
static void v_inspect(void)
{
    if (!v_screen) { v_bad=1; return; }
    volatile uint32_t *s=UNCACHEABLE(v_screen);
    const unsigned marker=0x59595959u;
    for (int i=0;i<16;i++)
        if (s[-i-1]!=marker || s[QR_WORDS+i]!=marker) v_bad=2;
    unsigned changed=0;
    for (int y=0;y<480;y++)
    {
        for (int x=0;x<360;x++)
        {
            if (s[y*360+x]==marker) continue;
            if (x<18 || x>=342 || y<24 || y>=456) v_bad=3;
            ++changed;
        }
    }
    v_current=qr_digest(s);
    if (!changed) ++v_restores;
    else if (changed<1000) v_bad=4;
    ++v_swaps;
}
"""

def inject(tree, missing):
    folder=tree/"src"
    play=folder/"play.inc"
    text=play.read_text().replace('#include "viewer.inc"',(folder/"viewer.inc").read_text())
    start=text.index("static int pview_page(")
    end=text.index("\n}",start)+2
    text=text[:start]+"""static int pview_page(uintptr_t page)
{
    return page && v_page()==page && PLAY_MODE && DISPLAY_STATEOBJ &&
           DISPLAY_IS_ON && !EXT_MONITOR_CONNECTED && !lv && !lens_info.job_state &&
           !lab_stopping();
}"""+text[end:]
    text=text.replace("qr_page()", "v_page()")
    start=text.index("static int pview_swap(")
    end=text.index("\n}",start)
    block=text[start:end]
    q.require(block.count("    return 1;")==1,"swap insertion")
    text=text[:start]+block.replace("    return 1;","    v_inspect();\n    return 1;")+text[end:]
    tag="    v.page=pv_idle ? 0 : v_page();"
    q.require(text.count(tag)==1,"page acquisition")
    text=text.replace(tag,"    ++v_seen;\n"+("    if (v_seen==2) v_missing=1;\n" if missing else "")+tag)
    play.write_text(VIEW+text)


def check(missing):
    seen={}
    def verify(label,read,state):
        def valid(cond,msg):
            if not cond:
                raise RuntimeError(f"{label} {msg} {state}")
        valid(state["qtest_stage"]==2 and state["v_screen"],"unallocated synthetic display")
        valid(not state["v_bad"],"guard or empty image")
        current=state["v_current"]
        native=current==state["v_base"]
        restored=label in ("canon","exit")
        fallback=missing and label in ("again","exit")
        if restored or fallback:
            valid(native and state["v_restores"],"lost native display")
        else:
            # While a full decode is running a one-frame viewer may
            # temporarily swap the native page back to free its buffer.
            valid(not state["pview_bmp"] and state["v_swaps"],"unexpected bitmap fallback")
            if label in ("warm","preloaded","info","detail"):
                valid(not native,"image missing when settled")
        seen[label]=state
        if label=="warm":
            valid(state["pv_loaded"],"no prefetch")
        elif label=="preloaded":
            valid(state["pv_uses"] and current!=seen["warm"]["v_current"],"preload not displayed")
        elif label=="info":
            valid(current==seen["preloaded"]["v_current"],"info changed YUV")
        elif label=="detail":
            valid(state["pv_detail"] and current!=seen["selected"]["v_current"],"zoom unchanged")
        elif label=="canon":
            valid(state["v_swaps"]>=5 and not state["lab_viewing"],"PLAY handoff")
        elif label=="again":
            valid(state["v_seen"]==2 and bool(state["pview_bmp"])==missing,"reopening backend")
        elif label=="exit":
            if missing:
                valid(state["v_missing"] and state["v_swaps"]==seen["canon"]["v_swaps"],"swap on missing page")
            else:
                valid(state["v_restores"]>seen["canon"]["v_restores"],"MENU restoration")
    return verify


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--missing",action="store_true",help="Withhold the synthetic page on second PLAY")
    args=parser.parse_args()
    os.environ["STUDIO_S15_RELEASE"]="s16"
    q.CAPTURE=SCREEN
    with tempfile.TemporaryDirectory(prefix="s16-yuv-",dir=q.WORK) as tmp:
        payload,fields=q.temporary_build(Path(tmp),False,None,lambda t: inject(t,args.missing))
        extra={k:fields[k] for k in ("qtest_stage","qtest_free","qtest_cluster")}
        with (payload.parent/"magiclantern").open("rb") as f:
            symbols=ELFFile(f).get_section_by_name(".symtab")
            for k in ("v_screen","v_base","v_current","v_swaps","v_bad","v_seen","v_restores","v_missing"):
                extra[k]=(symbols.get_symbol_by_name(k)[0]["st_value"],4)
        gallery.run(override=payload,extra=extra,verify=check(args.missing))
    print("PASS synthetic YUV page, swaps, red zones, restore, prefetch and zoom",
          "missing on reopen" if args.missing else "two native sessions")


if __name__=="__main__":
    main()
