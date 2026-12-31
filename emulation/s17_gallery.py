#!/usr/bin/env python3
"""S17 release regression. Use only local backup copies and an ephemeral FAT.

The regular QEMU instance has no YUV page. s17_yuv.py drives this same
sequence with a guarded page. s17_index.py checks the thumbnail-only path.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import time

from s16_gallery import q, disk, WORK, ELFFile

ROOT = q.run.PROJECT
GRID = 0xffffffff
STATE = """pview_count lab_viewing pview_bmp pview_pos pv_zoom pv_info pv_kind
           pv_tiles pv_loaded pv_detail pv_uses pv_dx pv_dy pview_fallbacks
           pview_hits pv_presented pview_leave gui_state pv_ticket pv_request
           pv_delivered pv_quality pv_ui_event pv_ui""".split()


def symbols(arm, keys):
    with (arm / "magiclantern").open("rb") as binary:
        table = ELFFile(binary).get_section_by_name(".symtab")
        fields = {}
        for name in keys:
            items = table.get_symbol_by_name(name)
            q.require(items and items[0]["st_size"] == 4, "S17 metric " + name)
            fields[name] = items[0]["st_value"], 4
    return fields


def jpg_inputs():
    records = json.loads((ROOT / "private/organization/s17-photo-backup.json").read_text(encoding="utf-8-sig"))
    return sorted((r for r in records if r["Path"].endswith(".JPG")),
                  key=lambda r: r["Path"], reverse=True)


def output(tag):
    folder = Path(tempfile.mkdtemp(prefix=f"s17-{tag}-", dir=ROOT / "private/emulation"))
    print(folder, flush=True)
    return folder


def hashes(folder):
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


@contextmanager
def fixture(out, override=None, extra=(), headers=False):
    libs = q.run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",
                      QEMU_AUDIO_DRV="none", SDL_AUDIODRIVER="dummy")
    release = override or q.run.BUILDS["s17"]
    arm = override.parent if override else Path((WORK/"s17.path").read_text().strip())/"platform/700D.115/build"
    q.require((release/"autoexec.bin").read_bytes() == (arm/"autoexec.bin").read_bytes(), "S17 release / ELF mismatch")
    fields = symbols(arm, [*STATE, *extra])
    images = jpg_inputs()[:110 if headers else 11]
    q.require(len(images) == (110 if headers else 11), "fixture count")
    with q.virtual_body(release) as folder:
        base = folder/"DCIM/100CANON"
        base.mkdir(parents=True)
        for entry in images:
            src = ROOT/entry["Backup"].replace("\\", "/")
            dst = base/src.name
            if headers:
                # Keep each IFD1 valid and the main JPEG truncated. An
                # enlarged thumbnail must not be mistaken for the full image.
                with src.open("rb") as fp:
                    dst.write_bytes(fp.read(65536))
            else:
                shutil.copyfile(src, dst)
                q.require(hashlib.sha256(dst.read_bytes()).hexdigest().upper() == entry["SHA256"], src.name)
        if not headers:
            (base/"CHECK.JPG").write_bytes(b"TN"*500)
            shutil.copyfile(ROOT/"private/camera/s15a-new/DCIM/100CANON/IMG_3091.CR2", base/"IMG_3092.CR2")
        original = hashes(base.parent)
        disk(folder, "mcopy", "-so", base.parent, "::")
        shutil.copytree(ROOT/"private/settings/s17", folder/"SETTINGS")
        disk(folder, "mcopy", "-so", folder/"SETTINGS", "::ML")
        with q.observe(folder, out, fields) as (key, snap, read):
            yield key, snap, read, fields, images
        export = folder/"export"
        export.mkdir()
        for name in ("DCIM", "ML/FILM"):
            disk(folder, "mcopy", "-s", "::"+name, export)
        q.require(hashes(export/"DCIM") == original, "DCIM or CR2 changed")
        log = (export/"FILM/VIEW.LOG").read_text()
        (out/"VIEW.LOG").write_text(log)
        print(log, flush=True)
        q.require(log.count("V00") == (1 if headers else 2), "successful sessions")
        q.require(not list((export/"FILM").rglob("PV*.BIN")), "unexpected historical preview file")


def delivered(s):
    # Input and completion are different events. A request can already
    # carry the next file number while the previous picture is still up.
    return (s["lab_viewing"] and s["pv_presented"] and
            s["pv_request"] == s["pv_ticket"] and
            s["pv_delivered"] == s["pv_ticket"]+1)


def wait_for(label, cond, read, fields, snap, timeout=90):
    stop = time.monotonic()+timeout
    while True:
        s = read(*fields)
        if cond(s):
            return s
        if time.monotonic() > stop:
            snap("failed-"+label)
            raise RuntimeError(f"{label} {s}")
        time.sleep(.18)


def run(override=None, extra=(), check=None, out=None, join=False):
    out = out or output("gallery")
    states = {}
    if join:
        extra = [*extra, "pv_rows", "pv_joined", "pv_background", "pv_target"]
    with fixture(out, override, extra) as (key, snap, read, fields, images):
        def wait(label, pos, level=0, *, when=None, closed=False):
            def ready(s):
                if not closed:
                    if not delivered(s) or s["pview_count"] != 11:
                        return False
                    if (s["pview_pos"], s["pv_zoom"]) != (pos, level):
                        return False
                    if level != GRID and (s["pv_quality"] != 2 or s["pv_kind"] != (3 if level else 0)):
                        return False
                return when is None or when(s)

            s = wait_for(label, ready, read, fields, snap)
            indexed = (level == GRID or "grid" in states) and label not in ("again", "exit")
            q.require(s["pv_tiles"] == (9 if indexed else 0),
                      f"{label} IFD1 used outside index {s}")
            if not override and not closed:
                q.require(s["pview_bmp"] == 1, "missing native page should select bitmap")
            if check:
                check(label, s, read, fields)
            pixels = snap(label)
            if label in ("preloaded", "info", "clean", "hints"):
                # The controls are stored on the bitmap layer, which is
                # visible also when the image uses a synthetic YUV page.
                top = pixels[2160*10+24:2160*10+90]
                footer = pixels[2160*457:2160*477]
                if label == "preloaded":
                    controls[:]=[top, footer]
                else:
                    q.require((top == controls[0]) == (label != "clean"), label+" top bar")
                    if label == "info":
                        q.require(footer != controls[1], "INFO still showing the help bar")
            s["file"] = Path(images[s["pview_pos"]]["Path"].replace("\\", "/")).name
            states[label] = s
            (out/"state.json").write_text(json.dumps(states, indent=2))
            print(label, s["file"], "z", s["pv_zoom"], "request", s["pv_ticket"],
                  "quality", s["pv_quality"], "tiles", s["pv_tiles"],
                  "preloads", s["pv_loaded"], "used", s["pv_uses"], flush=True)
            return s

        controls = []
        key("9", 5.5)
        key("p", .65)
        wait("open", 0)
        wait("warm", 0, when=lambda s: s["pv_loaded"] > 0)
        key("left", .35)
        preloaded = wait("preloaded", 1, when=lambda s: s["pv_uses"] > 0)
        if join:
            pending = wait_for("pending", lambda s: s["pv_background"] and s["pv_target"] == 2
                               and 64 <= s["pv_rows"] <= 384, read, fields, snap, 12)
            print("reading in background", pending["pv_target"], "row", pending["pv_rows"], flush=True)
        for number, (name, mode) in enumerate((("info", 1), ("clean", 2), ("hints", 0)), 1):
            key("i", .16 if join else .35)
            changed = int(join and number > 1)
            ui = wait(name, 1+changed, when=lambda s: s["pv_info"] == s["pv_ui"] == mode)
            q.require(ui["pv_ticket"] == preloaded["pv_ticket"]+changed and
                      ui["pv_ui_event"] == preloaded["pv_ui_event"]+number,
                      "INFO cancelled the active JPEG")
            if join and number == 1:
                q.require(ui["pv_background"] and ui["pv_target"] == 2
                          and pending["pv_rows"] <= ui["pv_rows"] < 864
                          and ui["pview_fallbacks"] == pending["pview_fallbacks"],
                          "INFO only applied after background read")
                print("INFO applied while reading row", ui["pv_rows"], flush=True)
                key("left", .12)
                joined = wait("joined", 2)
                # A subsequent look-ahead may already have started while
                # the monitoring process samples the new display.
                ahead = int(bool(joined["pv_background"] and joined["pv_target"] == 3))
                q.require(joined["pv_joined"] == pending["pv_joined"]+1 and
                          joined["pv_uses"] == pending["pv_uses"]+1 and
                          joined["pview_fallbacks"] <= pending["pview_fallbacks"]+ahead,
                          "preload restarted on selection")
                print("confirmed joined", joined["pv_joined"], "uses", joined["pv_uses"], flush=True)
        if join:
            key("right", .28)
            wait("back", 1)
        key("q", .5)
        wait("grid", 1, GRID, when=lambda s: s["pv_tiles"] == 9)
        key("right", .35)
        wait("grid-right", 2, GRID)
        key("spc", .35)
        wait("selected", 2)
        for level, name in enumerate(("two", "four", "pixel"), start=1):
            key("z", .3)
            wait(name, 2, level)
        key("right", .23)
        key("down", .25)
        wait("panned", 2, 3, when=lambda s: s["pv_dx"] == 162 and s["pv_dy"] == 108)
        key("x", .35)
        wait("reduced", 2, 2)
        key("spc", .4)
        fit = wait("fit", 2, when=lambda s: not s["pv_dx"] and not s["pv_dy"])
        # Skip four pictures before the decoder can finish the first one.
        # Verify the last input and actual frame, not just an updated label.
        for _ in range(4):
            key("bracket_left", .24)
        wait("scrub", 6, when=lambda s: s["pv_ticket"] >= fit["pv_ticket"]+4)
        key("p", 1.35)
        wait("canon", None, when=lambda s: not s["lab_viewing"] and s["gui_state"] == 1, closed=True)
        key("p", 1.2)
        key("p", .6)
        wait("again", 0)
        key("m", 1.4)
        wait("exit", None, when=lambda s: not s["lab_viewing"] and not s["gui_state"], closed=True)
    print("PASS 11 JPEGs, preload, INFO, contact sheet, 2x/4x/1:1, pan, scrub, PLAY/MENU, DCIM intact")
    return out


if __name__ == "__main__":
    run()
