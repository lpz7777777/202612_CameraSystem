#!/usr/bin/env python3
"""S17 QEMU-only synthetic native LCD. Dump firmware-rendered full-size UYVY.

Only a copy of the source tree is instrumented. The camera's real screen
address is never used. The two 64-byte guard bands are outside the display.
Use s17_quality.py on the output directory to compare against the JPEG.
"""
import argparse
import os
from pathlib import Path
import tempfile

import s17_gallery as gallery
from s16_yuv import SCREEN

q = gallery.q
WORDS = 720*480//2
FIELDS = """qtest_stage qtest_free qtest_cluster v_screen v_base v_current
            v_swaps v_bad v_seen v_restores v_missing""".split()
CAPTURE = {"warm", "preloaded", "joined", "selected", "two", "four", "pixel", "panned", "fit", "scrub"}

VIEW = r"""
volatile unsigned v_screen,v_base,v_current,v_swaps,v_bad,v_seen,v_restores,v_missing;
static uintptr_t v_page(void)
{
    return v_missing ? 0 : (uintptr_t)v_screen;
}
/* Check both red zones after every swap, including transient frames. A
 * native restoration must restore all 172800 words. The entire page
 * including the area outside S16's 648x432 center belongs to the image. */
static void v_inspect(void)
{
    if (!v_screen) { v_bad=1; return; }
    volatile uint32_t *s=UNCACHEABLE(v_screen);
    const unsigned marker=0x59595959u;
    for (int i=0;i<16;i++)
        if (s[-i-1]!=marker || s[QR_WORDS+i]!=marker) v_bad=2;
    unsigned changed=0;
    for (int i=0;i<QR_WORDS;i++)
        if (s[i]!=marker) ++changed;
    if (!changed) ++v_restores;
    else if (changed<1000) v_bad=3;
    v_current=qr_digest(s);
    ++v_swaps;
}
"""


def inject(tree, missing, join=False):
    src = tree/"src"
    play = src/"play.inc"
    text = play.read_text().replace('#include "viewer.inc"', (src/"viewer.inc").read_text())
    start = text.index("static int pview_page(")
    end = text.index("\n}", start)+2
    text = text[:start]+"""static int pview_page(uintptr_t page)
{
    return page && v_page()==page && PLAY_MODE && DISPLAY_STATEOBJ &&
           DISPLAY_IS_ON && !EXT_MONITOR_CONNECTED && !lv && !lens_info.job_state &&
           !lab_stopping();
}"""+text[end:]
    text = text.replace("qr_page()", "v_page()")
    start = text.index("static int pview_swap(")
    end = text.index("\n}", start)
    block = text[start:end]
    q.require(block.count("    return 1;") == 1, "swap insertion")
    text = text[:start]+block.replace("    return 1;", "    v_inspect();\n    return 1;")+text[end:]
    tag = "    v.page=pv_idle ? 0 : v_page();"
    q.require(text.count(tag) == 1, "page acquisition")
    text = text.replace(tag, "    ++v_seen;\n"+("    if (v_seen==2) v_missing=1;\n" if missing else "")+tag)
    play.write_text(VIEW+text)
    if join:
        # Slow only IMG_3089 before a user input promotes it. This makes
        # the window for testing INFO and the next key deterministic on
        # fast hosts. Do not alter guest read, display, or cancel results.
        sharp = src/"sharp.inc"
        body = sharp.read_text()
        tag = "        if (i<top) continue;"
        q.require(body.count(tag) == 1, "join delay insertion")
        sharp.write_text(body.replace(tag, """        if (pv_background && pv_target==2 && pv_ticket==pv_request && !(i&63))
            msleep(180);
"""+tag))


def page(read, fields, address):
    size = WORDS*4+128
    fields["guarded"] = (address & ~0x40000000)-64, size
    try:
        raw = read("guarded")["guarded"].to_bytes(size, "little")
    finally:
        del fields["guarded"]
    q.require(raw[:64] == raw[-64:] == b"Y"*64, "changed YUV guard")
    return raw[64:-64]


def check(out, missing):
    seen = {}
    def verify(label, s, read, fields):
        def valid(cond, msg):
            if not cond:
                raise RuntimeError(f"{label} {msg} {s}")
        valid(s["qtest_stage"] == 2 and s["v_screen"], "unallocated LCD")
        valid(not s["v_bad"], "guard or empty image")
        current = s["v_current"]
        native = current == s["v_base"]
        restored = label in ("canon", "exit")
        fallback = missing and label in ("again", "exit")
        if restored or fallback:
            valid(native and s["v_restores"], "lost native display")
            valid(page(read, fields, s["v_screen"]) == b"Y"*(WORDS*4), "native pixels")
        else:
            valid(not native and not s["pview_bmp"] and s["v_swaps"], "not native YUV output")
        if label in CAPTURE:
            raw = page(read, fields, s["v_screen"])
            # The expected overscan area is now active photo content.
            valid(b"Y"*128 not in raw, "old 648x432 frame or missing scanline")
            (out/(label+".uyvy")).write_bytes(raw)
        seen[label] = s
        if label == "preloaded":
            valid(current != seen["warm"]["v_current"], "preloaded JPEG missing")
        elif label in ("info", "clean", "hints"):
            prior = seen.get("joined", seen["preloaded"])
            valid(current == prior["v_current"], "overlay changed pixels")
        elif label == "selected" and "joined" in seen:
            valid((out/"joined.uyvy").read_bytes() == (out/"selected.uyvy").read_bytes(),
                  "promoted preload differs from newly opened image")
        elif label in ("two", "four", "pixel", "panned"):
            valid(current != seen["selected"]["v_current"] and s["pv_detail"], "zoom unchanged")
            if label == "panned":
                valid(current != seen["pixel"]["v_current"], "pan unchanged")
        elif label == "fit":
            valid((out/"fit.uyvy").read_bytes() == (out/"selected.uyvy").read_bytes(), "fit differs from full JPEG")
        elif label == "canon":
            valid(s["v_swaps"] >= 9 and not s["lab_viewing"], "PLAY handoff")
        elif label == "again":
            valid(s["v_seen"] == 2 and bool(s["pview_bmp"]) == missing, "reopen backend")
        elif label == "exit":
            if missing:
                valid(s["v_missing"] and s["v_swaps"] == seen["canon"]["v_swaps"], "wrote missing page")
            else:
                valid(s["v_restores"] > seen["canon"]["v_restores"], "MENU restoration")
            print("checked", s["v_swaps"], "swaps,", s["v_restores"], "native restores")
    return verify


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--missing", action="store_true", help="No synthetic page on second PLAY")
    parser.add_argument("--join", action="store_true", help="Observe INFO and promotion during a slow read")
    args = parser.parse_args()
    os.environ["STUDIO_S15_RELEASE"] = "s17"
    q.CAPTURE = SCREEN
    out = gallery.output("yuv"+("-missing" if args.missing else "")+("-join" if args.join else ""))
    with tempfile.TemporaryDirectory(prefix="s17-yuv-", dir=q.WORK) as tmp:
        payload, _ = q.temporary_build(Path(tmp), False, None, lambda tree: inject(tree, args.missing, args.join))
        gallery.run(payload, FIELDS, check(out, args.missing), out, args.join)
    print("PASS 720x480 UYVY, guards, restore, detail and scrub",
          "missing on reopen" if args.missing else "two native sessions")


if __name__ == "__main__":
    main()
