#!/usr/bin/env python3
"""Check PLAY opening, transient display loss, MENU and real PLAY handoff.

WSL: python3 -B -u emulation/s15_play_stability.py
Add --only idle to force the native camera back to standby after frame 1.
Uses a throwaway copy of the latest S15 build and a disposable QEMU card.
No physical card, original photos or firmware images are written. QEMU has
no YUV page, so this test checks the normal BMP fallback. See s15_view_test
for the complementary guarded YUV, paging and cache corruption tests.
"""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile
import time

import s15_auto as camera
from s15_auto import (WORK, STATE, QuickBody, dashboard, disk, fixture,
                      observe, require, run, virtual_body)

CASES = {"repeat": 1, "lcd": 2, "mode": 4, "front": 8}
IDLE = 16
FIELDS = ("qt_phase", "qt_seen", "qt_labels", "qt_native", "qt_front",
          "pview_bmp", "pview_hits", "pview_fallbacks", "pview_leave")

# Only the viewer's observations of the two state predicates are changed.
# The camera's actual UI mode and the display state object remain untouched.
PRELUDE = r"""
volatile unsigned qt_phase,qt_seen,qt_labels,qt_native,qt_front,qt_fault;
static int qt_visible(unsigned mask,int real)
{
    if (real && qt_fault==mask) {qt_seen|=mask;return 0;}
    return real;
}
"""

# The first PLAY as well as all genuine follow-up presses go through the
# virtual MPU. Only the opening repeat enters the viewer handler directly.
INJECT = r"""
    while (!lab_viewing) msleep(10);
    if (QT_CASES & 1)
    {
        msleep(30);
        if (!lab_viewing || qt_labels) {qtest_stage=31;return;}
        struct event replay={.param=BGMT_PLAY};
        if (!studio_lab_play_event(&replay)) qt_seen|=1;
    }
    while (lab_viewing && !qt_labels) msleep(20);
    if (!lab_viewing) {qtest_stage=32;return;}
    qt_phase=1;
    for (int mask=2;mask<=8;mask*=2)
    {
        if (!(mask & QT_CASES)) continue;
        msleep(1100);
        if (!lab_viewing) {qtest_stage=33;return;}
        if (mask==8)
        {
            /* Force a real change of bitmap ownership, not a mocked read. */
            if (!canon_gui_front_buffer_disabled()) {qtest_stage=34;return;}
            canon_gui_enable_front_buffer(0);
            if (!canon_gui_front_buffer_disabled()) qt_seen|=8;
        }
        else qt_fault=mask;
        lab_signal(LAB_VIEW);
        msleep(140);
        qt_fault=0;
        msleep(700);
        if (!lab_viewing || !canon_gui_front_buffer_disabled())
            {qtest_stage=40+mask;return;}
        qt_phase=mask;
    }
    if (QT_CASES == 16)
    {
        /* Unlike the short mode predicate pulse, actually leave native PLAY.
         * The viewer must keep displaying the photo after the host is gone. */
        msleep(1100);
        if (!lab_viewing || !PLAY_MODE) {qtest_stage=51;return;}
        SetGUIRequestMode(0);
        for (int i=0;i<60 && (gui_state!=GUISTATE_IDLE || CURRENT_GUI_MODE);i++) msleep(20);
        if (gui_state!=GUISTATE_IDLE || CURRENT_GUI_MODE) {qtest_stage=52;return;}
        qt_seen|=16;
        msleep(1500);
        if (!lab_viewing) {qtest_stage=53;return;}
    }
    else msleep(1000);
    qt_phase=16;
    for (;;)
    {
        qt_native=PLAY_MODE;
        qt_front=canon_gui_front_buffer_disabled();
        msleep(30);
    }
"""


def inject(tree, cases):
    src = tree / "src"
    play = src / "play.inc"
    text = play.read_text().replace('#include "viewer.inc"', (src / "viewer.inc").read_text())
    for expr, bit in (("DISPLAY_IS_ON", 2), ("PLAY_MODE", 4)):
        text, count = re.subn(r"\b" + expr + r"\b", f"qt_visible({bit},!!({expr}))", text)
        require(count, f"{expr} observation point")
    label = text.index("\n{", text.index("static void pview_label(")) + 2
    play.write_text(PRELUDE + text[:label] + "\n    ++qt_labels;" + text[label:])
    script = src / "lab.inc"
    tag = "    qtest_stage = 3;"
    text = script.read_text()
    require(text.count(tag) == 1, "qtest task insertion point")
    script.write_text(text.replace(tag, tag + INJECT.replace("QT_CASES", str(cases))))


def layout(payload, fields):
    from elftools.elf.elffile import ELFFile
    with (payload.parent / "magiclantern").open("rb") as binary:
        symbols = ELFFile(binary).get_section_by_name(".symtab")
        for name in FIELDS:
            entry = symbols.get_symbol_by_name(name)
            require(entry and entry[0]["st_size"] == 4, name)
            fields[name] = (entry[0]["st_value"], 4)


def centre(image):
    """Exclude the frame margins and both labels from pixel comparisons."""
    return b"".join(bytes(image[3*(720*y+40):3*(720*y+680)]) for y in range(30, 450))


def exercise(folder, out, fields, cases):
    names = (*FIELDS, STATE, "gui_state", "lab_viewing", "pview_total", "qtest_stage")
    states = {}
    with observe(folder, out, fields) as (key, snap, read):
        def wait(label, condition, timeout=12):
            deadline = time.monotonic() + timeout
            while True:
                info = read(*names)
                if info["qtest_stage"] > 3 or time.monotonic() > deadline:
                    states[label + "-failure"] = info
                    (out / "observations.json").write_text(json.dumps(states, indent=2) + "\n")
                    snap("failure")
                    raise RuntimeError(f"{label} failed {info}")
                if condition(info):
                    print(label, info, flush=True)
                    states[label] = info
                    (out / "observations.json").write_text(json.dumps(states, indent=2) + "\n")
                    return info
                time.sleep(.08)

        QuickBody(key, snap).quick("menu", 0)
        key("spc", .95)
        key("spc", 1.65)
        key("delete", 1.7)
        require(dashboard(snap("home")), "standby")
        wait("ready", lambda v: v[STATE] == 3 and v["pview_total"] == 1, 150)
        key("p", .1)
        wait("opened", lambda v: v["lab_viewing"] and v["qt_phase"] == 1)
        time.sleep(.15)
        image = centre(snap("opened"))
        require(len(set(image)) > 8, "blank initial display")
        for label, mask in CASES.items():
            if mask == 1 or not mask & cases:
                continue
            wait(label, lambda v: v["qt_phase"] == mask and v["lab_viewing"])
            require(centre(snap(label)) == image, f"photo changed after {label}")
        stable = wait("stable", lambda v: v["qt_phase"] == 16 and v["lab_viewing"] and v["qt_front"])
        if cases == IDLE:
            require(centre(snap("idle")) == image, "viewfinder replaced the film photo after native exit")
        require(stable["qt_seen"] == cases, "viewer never sampled one of the injected conditions")
        require(stable["pview_hits"] and not stable["pview_fallbacks"] and stable["pview_bmp"],
                "cache and bitmap backend")
        key("m", 1.2)
        wait("menu-exit", lambda v: not v["lab_viewing"] and not v["qt_native"] and not v["gui_state"])
        key("p", 1.2)
        wait("reopened", lambda v: v["lab_viewing"] and v["qt_labels"] > stable["qt_labels"])
        require(centre(snap("reopened")) == image, "stale photo on reopen")
        key("p", 1.3)
        wait("canon", lambda v: v["qt_native"] and not v["lab_viewing"] and not v["qt_front"])
        snap("canon")
        key("p", 1.2)
        wait("exit", lambda v: not v["qt_native"] and not v["gui_state"] and not v["lab_viewing"])


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--only", choices=("clean", "idle", *CASES), help="Control run or one isolated transition")
    options = arg.parse_args()
    cases = {"clean": 0, "idle": IDLE, **CASES}.get(options.only, sum(CASES.values()))
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    out = Path(tempfile.mkdtemp(prefix="s15-play-", dir=run.PROJECT / "private/emulation"))
    print(out, flush=True)
    with tempfile.TemporaryDirectory(prefix="s15-play-", dir=WORK) as tmp:
        payload, fields = camera.temporary_build(Path(tmp), False, None, lambda t: inject(t, cases))
        layout(payload, fields)
        with virtual_body(payload) as folder:
            album = folder / "DCIM/100CANON"
            album.mkdir(parents=True)
            full = fixture(864)
            (album / "QTEST.JPG").write_bytes(full)
            disk(folder, "mcopy", "-so", album.parent, "::")
            exercise(folder, out, fields, cases)
            disk(folder, "mcopy", "-s", "::ML/FILM", folder)
            film = folder / "FILM"
            require((film / "BACKUP/100CANON/IMG_0001.JPG").read_bytes() == full, "original backup")
            log = (film / "VIEW.LOG").read_text()
            (out / "VIEW.LOG").write_text(log)
            require(log.count("V00") >= 2, "missing successful viewer exit logs")
    print("PASS viewer survived", options.only or "all four transitions", "and returned to Canon")


if __name__ == "__main__":
    main()
