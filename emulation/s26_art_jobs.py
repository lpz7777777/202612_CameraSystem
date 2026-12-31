"""Read EOS 700D Studio Debug > Development log in QEMU.

  source ~/ml700d-work/env.sh
  python3 -Bu emulation/s26_art_jobs.py --empty
  python3 -Bu emulation/s26_art_jobs.py

--empty uses the unmodified build. The default run adds a simulated shot on
the disposable SD and observes progress and completion on the camera LCD.
"""

import argparse
import hashlib
import os
import re
import struct
import sys
import tempfile
import time
from pathlib import Path

import s15_auto as q
from s4_check import crop
from s5_check import active_tab
from s8_detect import GOLD
from s9_menu_test import QuickBody, selected
from s15_monitor_test import value
from s23_art import hook, verify
from studio_check import require, rgb


def glyphs(build):
    # Match the actual 28-pixel bitmaps of the read-only values. The row
    # labels remain Chinese, and have no overlap with these ASCII values.
    data = (build / "ML/fonts/argnor28.rbf").read_bytes()
    n, _, h, _, first, _, _, widths, start = struct.unpack_from("<9I", data, 72)
    require(h == 28 and n % h == 0, "Unexpected monitor font")
    patterns = []
    for ch in "0123456789#-+% /FJGPLUTs":
        i = ord(ch) - first
        base = start + n * i
        patterns.append(
            (
                ch,
                [
                    sum(((data[base + y * (n // h) + x // 8] >> (x % 8)) & 1) << y for y in range(h))
                    for x in range(data[widths + i])
                ],
            )
        )
    return sorted(patterns, key=lambda item: -len(item[1]))


def inspect(build, fields, out, empty):
    font = glyphs(build)

    def verify_rows(label, frame):
        result = [value(frame, i, font) for i in range(8)]
        print(label, result, flush=True)
        require(result[1] == "0 / 0 / 0" and result[3:] == ["--"] * 5, "Unexpected warning or history")
        if label == "live":
            require(re.fullmatch(r"#0001  LUT [1-9][0-9]?%  \+0", result[0]), "Active row")
        else:
            require(result[0] == "--   +0", "Unexpected active task")
        if label == "done":
            require(re.fullmatch(r"#0001  F06  JPG  [1-9][0-9]*s", result[2]), "Wrong completed job")
        else:
            require(result[2] == "--", "Unexpected previous task")
        return result

    with q.virtual_body(build) as folder:
        if not empty:
            data = q.fixture(864)
            album = folder / "DCIM/100CANON"
            album.mkdir(parents=True)
            (album / "QTEST.JPG").write_bytes(data)
            q.disk(folder, "mcopy", "-so", album.parent, "::")
        with q.observe(folder, out, fields) as (key, snap, read):
            body = QuickBody(key, snap)

            def state(label):
                info = read(*fields)
                info["headroom"] = info["heap_size"] - info["heap_peak"]
                print(label, info, flush=True)
                return info

            def jobs(label):
                body.quick(label, 0)
                key("left", 0.85)
                key("left", 0.85)
                # With an active film, ML inserts the Modified tab after Help.
                tab = snap(label + "-tab")
                if rgb(tab, active_tab(tab, GOLD), 17) == GOLD:
                    key("left", 0.85)
                debug = snap(label + "-debug")
                x = active_tab(debug, GOLD)
                require(all(rgb(debug, x + i, 27) == GOLD for i in (-11, 0, 11)), "Debug icon")
                pos = selected(debug)
                if pos == 0:
                    key("down", 0.6)
                require(selected(snap(label + "-log")) == 1, "Development log position")
                key("spc", 1.15)
                a = snap(label + "-rows")
                require(selected(a) == 0, "First row")
                key("bracket_right", 0.95)
                b = snap(label + "-refresh")
                require(selected(b) == 0, "Refresh changed selection")
                key("up", 0.6)
                require(selected(snap(label + "-end")) == 7, "Eighth row")
                key("down", 0.55)
                key("q", 0.8)
                require(selected(snap(label + "-exit")) == 1, "Debug submenu close")
                key("delete", 1.5)
                verify_rows(label, a)
                verify_rows(label, b)
                return a, b

            state("boot")
            if empty:
                jobs("empty")
                state("end")
            else:
                body.quick("develop", 0)
                key("spc", 1.4)
                for _ in range(5):
                    key("bracket_right", 0.65)
                snap("choose")
                key("spc", 1.7)
                key("delete", 1.6)
                time.sleep(3)
                info = state("before")
                a, b = jobs("live")
                require(info[q.STATE] == 2, "Shot not active")
                start = time.monotonic()
                while read(q.STATE)[q.STATE] < 3:
                    require(time.monotonic() - start < 120, "JPEG stalled")
                    time.sleep(0.6)
                info = state("finished")
                require(info[q.STATE] == 3 and info[q.PROGRESS] == 100, "C200 not completed")
                c, d = jobs("done")
                for i in (0, 2):
                    y = 70 + 43 * i
                    require(
                        crop(b, 400, y, 682, y + 28) != crop(c, 400, y, 682, y + 28),
                        "Expected row change",
                    )
                state("end")
        if not empty:
            q.disk(folder, "mcopy", "-s", "::DCIM", out)
            q.disk(folder, "mcopy", "-s", "::ML/FILM", folder)
            film = folder / "FILM"
            require((film / "BACKUP/100CANON" / q.SHOT).read_bytes() == data, "Backup")
            verify(data, (out / "DCIM/100CANON" / q.SHOT).read_bytes(), 864)
    print("PASS debug, 8 rows, dial refresh, return", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--empty", action="store_true")
    args = p.parse_args()
    libs = q.run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(
        STUDIO_S15_RELEASE="s26",
        LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",
        QEMU_AUDIO_DRV="none",
        SDL_AUDIODRIVER="dummy",
    )
    out = Path(tempfile.mkdtemp(prefix="s26-jobs-", dir=q.run.PROJECT / "private/emulation"))
    sys.path.append(str(q.WORK / "env/usr/lib/python3/dist-packages"))
    from elftools.elf.elffile import ELFFile

    with tempfile.TemporaryDirectory(prefix="jobs-qemu-", dir=q.WORK) as temp:
        src = Path((q.WORK / "s26.path").read_text().strip())
        print(
            out,
            src,
            hashlib.sha256((src / "platform/700D.115/build/autoexec.bin").read_bytes()).hexdigest(),
            flush=True,
        )
        if args.empty:
            binary = src / "platform/700D.115/build"
            payload = q.run.BUILDS["s26"]
            require(
                (payload / "autoexec.bin").read_bytes() == (binary / "autoexec.bin").read_bytes(),
                "Mismatched release",
            )
        else:
            payload, _ = q.temporary_build(Path(temp), False, None, lambda t: hook(t, 241540))
            binary = payload.parent
        fields = {"heap_size": (0x4B910, 4), "heap_used": (0x4B924, 4), "heap_peak": (0x4B920, 4)}
        with (binary / "magiclantern").open("rb") as elf:
            symbols = ELFFile(elf).get_section_by_name(".symtab")
            for k in [
                q.STATE,
                q.PROGRESS,
                "lab_error",
                "recent_total",
                "lab_active_number",
                "q_review",
                "q_skipped",
            ]:
                v = symbols.get_symbol_by_name(k)
                if v:
                    fields[k] = (v[0]["st_value"], v[0]["st_size"])
        inspect(payload, fields, out, args.empty)


if __name__ == "__main__":
    main()
