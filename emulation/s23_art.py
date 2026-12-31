#!/usr/bin/env python3
"""QEMU LCD/worker regression. Run from the project root under WSL.

  source ~/ml700d-work/env.sh
  python3 -Bu emulation/s23_art.py --build s22 --expect-old
  python3 -Bu emulation/s23_art.py --build s23 --theme C --spin
  python3 -Bu emulation/s23_art.py --build s23 --theme E --list-first --spin

Only the temporary virtual build is instrumented. The synthetic C200 shot
runs the real JPEG pipeline. Each output row adds a short scheduling delay
so the menu is exercised while the workspaces are resident. Limit single
pinned allocations to the 241540-byte contiguous region measured on the
S22 camera, including its usual 2048-byte headroom. This models one aspect
of memory fragmentation, not the device's actual heap or frame timing.
"""

import argparse
import hashlib
import json
import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import s15_auto as q
from film_transition import record, scan_role, screen
from s4_check import crop, selected_row
from s5_check import center, check_markers
from s8_detect import GOLD, dashboard
from s9_menu_test import QuickBody, check_picker
from s15_develop import reference, require, samples
from studio_check import rgb


def replace(path, old, new):
    code = path.read_text()
    require(code.count(old) == 1, "Unknown test hook " + old)
    path.write_text(code.replace(old, new))


def hook(tree, cap):
    src = tree / "src"
    lab = src / "lab.inc"
    replace(lab, q.CAPTURE, q.CAPTURE.replace("lab_active()!=1", "lab_active()!=6"))
    replace(
        lab,
        "    unsigned row=0,last_notice=0",
        """
    extern volatile int qtest_pause, qtest_checkpoint;
    ++qtest_checkpoint;
    qtest_pause = 1;
    unsigned row=0,last_notice=0""",
    )
    replace(
        lab,
        "        int pct=(int)(row*99/h);",
        """        msleep(10);
        int pct=(int)(row*99/h);""",
    )
    replace(
        lab,
        "    lab_stage=57;",
        """    qtest_pause = 0;
    lab_stage=57;""",
    )
    mem = src / "mem.c"
    replace(
        mem,
        "    if (flags & MEM_LAB_PIN)\n    {",
        """    if (flags & MEM_LAB_PIN)
    {
        extern volatile int qtest_pause;
        if (qtest_pause && %d && size+2048u >= %du) return -1;"""
        % (int(bool(cap)), cap),
    )
    with mem.open("a") as f:
        f.write("\nvolatile int qtest_pause, qtest_checkpoint;\n")


@contextmanager
def observe_shelf(folder, out, fields):
    """Reuse the guest monitor for transient sampling, without a second reader."""
    frame = q.run.frame
    proc = None

    def capture(child, *args, **kwargs):
        nonlocal proc
        proc = child
        return frame(child, *args, **kwargs)

    with patch.object(q.run, "frame", capture), q.observe(folder, out, fields) as (key, snap, read):

        def sample(label, k, delay):
            # Compare the static tab, rolls and selection markers. The 386px
            # caption contains live progress and changes between frames.
            begin = time.monotonic()
            pics, rows = record(proc, folder, k, delay, 0.003)
            cut = slice(55 * 2160, 313 * 2160)
            count = len(rows)
            # When the host is busy the initial SD read can outlast the
            # sample burst. Continue observing, without resending any key.
            while pics[0][cut] == pics[-1][cut] and time.monotonic() - begin < 3:
                image = q.run.frame(proc, folder, 0.018)
                if image != pics[-1]:
                    pics.append(image)
                count += 1
            tail = q.run.frame(proc, folder, 0.075)
            if tail != pics[-1]:
                pics.append(tail)
            count += 1
            if pics[0][cut] == pics[-1][cut]:
                q.run.save_png(pics[-1], out / (label + "-unchanged.png"))
            states = []
            reached = False
            for i, pic in enumerate(pics):
                role = scan_role(pic[cut], pics[0][cut], pics[-1][cut])
                page = "gallery" if rgb(pic, 65, 89) == GOLD and rgb(pic, 20, 75) != GOLD else screen(pic)
                states.append((page, role))
                if role == "other" or (reached and role == "source"):
                    q.run.save_png(pic, out / (label + "-unexpected-" + str(i) + ".png"))
                    raise RuntimeError(f"{label} unexpected transition {states}")
                reached |= role == "target"
            require(pics[0][cut] != pics[-1][cut], f"{label} unchanged")
            print(label, count, "samples", states, flush=True)

        def spin():
            # Opposite bursts return to the same roll. Look for a list
            # between redraws when the latest wheel event invalidates
            # artwork that is still being read from the virtual SD.
            start = time.monotonic()
            i = total = bad = 0
            bad_frames = 0
            sequence = ["bracket_right"] * 5 + ["bracket_left"] * 5
            markers = []
            previous = None
            while time.monotonic() - start < 2.8:
                if i < len(sequence) and time.monotonic() - start >= 0.115 * i:
                    q.run.send(proc, f"sendkey {sequence[i]} 30")
                    i += 1
                image = q.run.frame(proc, folder, 0.002)
                total += 1
                if image != previous:
                    previous = image
                    page = screen(image)
                    if rgb(image, 65, 89) == GOLD:
                        indices = [j for j in range(11) if rgb(image, 265 + 19 * j, 307) == GOLD]
                        if len(indices) == 1:
                            stock = (indices[0] + 1) % 11
                            if not markers or markers[-1] != stock:
                                markers.append(stock)
                    if page in ("list", "canon", "black", "blank"):
                        if not bad:
                            q.run.save_png(image, out / "spin-glitch.png")
                        bad += 1
                if page in ("list", "canon", "black", "blank"):
                    bad_frames += 1
            print(
                "spin",
                i,
                "events",
                total,
                "samples",
                bad_frames,
                "unexpected samples",
                bad,
                "unexpected changes, visible stock IDs",
                markers,
                flush=True,
            )
            return i == len(sequence) and not bad and 6 in markers

        yield key, snap, read, sample, spin


def verify(data, dst, side):
    require(data != dst and dst.endswith(b"\xff\xd9"), "No processed JPEG")
    for x, y, n in [(data, dst, side), (q.thumbnail(data), q.thumbnail(dst), 120)]:
        if n == side:
            src, result = samples(x, n), samples(y, n)
        else:
            a, src = json.loads(q.pillow(x))
            b, result = json.loads(q.pillow(y))
            require(a == b == [160, 120], "Exif thumbnail")
        errors = [abs(v - w) for u, t in zip(reference(6, src), result) for v, w in zip(u, t)]
        mae = sum(errors) / len(errors)
        print(f"  C200 RGB MAE {mae:.2f} / 255", flush=True)
        require(mae < 4, "Wrong film in processed shot")


def exercise(payload, fields, out, args):
    asset_keys = [
        k
        for k in fields
        if k.startswith("art_") or k in ("studio_rt_denied", "studio_rolls", "roll_data")
    ]
    side = 864
    data = q.fixture(side)
    with q.virtual_body(payload) as folder:
        # Inspect the installed virtual FAT image, not just the compiler's
        # staging directory. No access to any physical SD card.
        for item in ("shelf.dat", "dials.dat"):
            rel = Path("ML/data") / item
            ref = (q.run.BUILDS[args.build] / rel).read_bytes()
            q.disk(folder, "mcopy", "::" + str(rel), folder / item)
            require(
                (folder / item).read_bytes() == ref == (payload / rel).read_bytes(),
                f"Mismatched virtual card {item}",
            )
            print("Virtual SD", item, len(ref), hashlib.sha256(ref).hexdigest(), flush=True)
        album = folder / "DCIM/100CANON"
        album.mkdir(parents=True)
        (album / "QTEST.JPG").write_bytes(data)
        q.disk(folder, "mcopy", "-so", album.parent, "::")
        with observe_shelf(folder, out, fields) as (key, snap, read, sample, spin):
            body = QuickBody(key, snap)
            last = 0

            def status(label):
                nonlocal last
                info = read(
                    q.STATE, q.PROGRESS, "lab_shot_id", "qtest_pause", "lab_error", "qtest_checkpoint"
                )
                print(label, info, flush=True)
                require(info["qtest_checkpoint"] == 1 and info[q.PROGRESS] >= last, "JPEG restarted")
                last = info[q.PROGRESS]
                return info

            def busy(label):
                info = status(label)
                require(
                    info[q.STATE] == 2
                    and 0 < info[q.PROGRESS] < 100
                    and info["qtest_pause"] == 1
                    and info["lab_shot_id"] == 6
                    and info["lab_error"] == 0,
                    "Test outside C200 worker",
                )

            def checked(label, checker, *expected):
                # A renderer may still be loading from the busy virtual card.
                # Never resend SET or a wheel event; poll that single change.
                deadline = time.monotonic() + 3
                while True:
                    frame = snap(label)
                    try:
                        checker(frame, *expected)
                        return frame
                    except RuntimeError:
                        if time.monotonic() >= deadline:
                            raise
                        time.sleep(0.15)

            def picker(label, target):
                return checked(label, check_picker, target)

            body.expect("start-iris", "A")
            body.quick("theme-start", 6)
            key("spc", 1)
            a = picker("reference-A", "A")

            def blades(f):
                return crop(f, 90, 75, 317, 296)

            reference_iris = blades(a)
            for _ in range(1 if args.theme == "C" else 2):
                key("bracket_right", 0.55)
            picker("switch-away", args.theme)
            key("spc", 0.65)
            body.close("start-" + args.theme, args.theme)

            body.quick("initial", 0)
            key("spc", 1.0)
            artwork = {}
            for i in range(1, 8):
                if i != 1:
                    key("bracket_right", 0.55)
                artwork[i] = center(checked("reference-" + str(i), check_markers, GOLD, 0, i - 1, 11))
            require(len(set(artwork.values())) == 7, "Need distinct LCD references")
            key("bracket_left", 0.55)
            require(
                center(checked("preselect", check_markers, GOLD, 0, 5, 11)) == artwork[6],
                "C200 not selected",
            )
            key("spc", 1.6)
            if args.list_first:
                key("q", 0.8)
                selected_row(snap("start-list"), GOLD)
            key("delete", 1.5)
            start = time.monotonic()
            while True:
                info = read(q.STATE, q.PROGRESS, "lab_error", "qtest_pause")
                if info[q.STATE] >= 3 or info[q.PROGRESS] > 1:
                    print(
                        "Memory at JPEG start or failure",
                        read(
                            "heap_free",
                            "heap_max",
                            "small_free",
                            "heap_size",
                            "heap_used",
                            "heap_peak",
                            *asset_keys,
                        ),
                        flush=True,
                    )
                    if info[q.STATE] >= 3:
                        snap("failure")
                if info[q.STATE] == 2 and info[q.PROGRESS] > 1:
                    break
                require(info[q.STATE] < 3 and time.monotonic() - start < 25, f"shot did not start {info}")
                time.sleep(0.15)
            busy("started")
            body.quick("theme-busy", 6)
            key("spc", 0.95)
            picker("theme-before", args.theme)
            for _ in range(1 if args.theme == "C" else 2):
                key("bracket_left", 0.8)
            preview = picker("theme-preview", "A")
            key("spc", 0.7)
            key("delete", 1.4)
            home = snap("theme-result")
            iris = blades(preview) == reference_iris and dashboard(home) == "A"
            print(
                "A: preview pixel match",
                blades(preview) == reference_iris,
                "dashboard",
                dashboard(home),
                flush=True,
            )
            busy("after A")
            body.quick("shelf-busy", 0)
            key("spc", 1.1)

            def toggle(label, k, delay):
                if args.expect_old:
                    key(k, delay)
                else:
                    sample(label, k, delay)

            if args.list_first:
                checked("list-busy", selected_row, GOLD)
                toggle("first-q", "q", 1)
            elif not args.expect_old:
                checked("gallery-loaded", check_markers, GOLD, 0, 5, 11)

            def gallery(label):
                image = center(snap(label))
                stock = next((i for i, v in artwork.items() if image == v), None)
                print(label, "LCD stock", stock, flush=True)
                return stock

            before = gallery("gallery-busy")
            results = []
            for i in range(3):
                toggle(f"to-list-{i}", "q", 0.7)
                selected_row(snap(f"list-{i}"), GOLD)
                toggle(f"to-shelf-{i}", "q", 0.85)
                results.append(gallery(f"gallery-{i}"))
            toggle("next", "bracket_right", 0.65)
            after = gallery("next")
            toggle("back", "bracket_left", 0.65)
            back = gallery("back")
            spin_ok = True
            if args.spin:
                print("Before spin", read(*asset_keys), flush=True)
                spin_ok = spin()
                print("After spin", read(*asset_keys), flush=True)
                spin_ok = gallery("spin-end") == before and spin_ok
            busy("after Q")
            key("delete", 1.5)
            back_home = dashboard(snap("exit"))
            while True:
                info = read(q.STATE, q.PROGRESS, "qtest_stage", "lab_error")
                if info[q.STATE] >= 3:
                    break
                require(time.monotonic() - start < 150, f"C200 job stuck {info}")
                time.sleep(1)
            require(
                info[q.STATE] == 3 and info[q.PROGRESS] == 100 and info["qtest_stage"] == 3,
                f"shot failed {info}",
            )
            status("completed")
            time.sleep(0.6)
            snap("finished")
        dcim = out / "DCIM/100CANON"
        q.disk(folder, "mcopy", "-s", "::DCIM", out)
        q.disk(folder, "mcopy", "-s", "::ML/FILM", folder)
        film = folder / "FILM"
        log = (film / (args.build.upper() + ".LOG")).read_text()
        print(log, flush=True)
        require(
            "film=06 E00 state=3 pct=100" in log
            and "tries=0 reopen=0" in log
            and len(log.splitlines()) == 1,
            "Missing or duplicate C200 result",
        )
        require((film / "BACKUP/100CANON" / q.SHOT).read_bytes() == data, "Backup differs")
        require(not list((film / "OUT").rglob("*")), "Temporary output residue")
        verify(data, (dcim / q.SHOT).read_bytes(), side)
        if args.expect_old:
            require(
                not iris and not any([before, *results, after, back]),
                "Did not reproduce both missing art paths",
            )
            print("REPRODUCED missing iris and no shelf on three Q toggles during C200")
        else:
            require(iris and back_home == "A", "Missing active iris")
            require(spin_ok, "Transient fallback or lost wheel event")
            require(
                before == 6 and results == [before] * 3 and after == before + 1 and back == before,
                "Q or dial did not restore the requested artwork",
            )
            print(
                "PASS C200 full JPEG, thumbnail and backup. LCD matched A and shelf after trim, 3 Q cycles and dial"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", default="s23", choices=("s22", "s23", "s24", "s25", "s26", "s27", "s28"))
    parser.add_argument("--expect-old", action="store_true")
    parser.add_argument("--theme", choices=("C", "E"), default="C")
    parser.add_argument("--list-first", action="store_true")
    parser.add_argument("--spin", action="store_true")
    parser.add_argument("--cap", type=int, default=241540)
    args = parser.parse_args()
    if args.cap < 0 or (args.expect_old and (args.build != "s22" or args.spin)):
        parser.error("Invalid test settings")
    libs = q.run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(
        STUDIO_S15_RELEASE=args.build,
        LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",
        QEMU_AUDIO_DRV="none",
        SDL_AUDIODRIVER="dummy",
    )
    out = Path(tempfile.mkdtemp(prefix=args.build + "-art-", dir=q.run.PROJECT / "private/emulation"))
    release = (q.run.BUILDS[args.build] / "autoexec.bin").read_bytes()
    source = Path((q.WORK / (args.build + ".path")).read_text().strip())
    require(
        (source / "platform/700D.115/build/autoexec.bin").read_bytes() == release, "Mismatched release"
    )
    print(out, args, "base", hashlib.sha256(release).hexdigest(), flush=True)
    with tempfile.TemporaryDirectory(prefix="art-qemu-", dir=q.WORK) as tmp:
        payload, fields = q.temporary_build(Path(tmp), False, None, lambda tree: hook(tree, args.cap))
        from elftools.elf.elffile import ELFFile

        with (payload.parent / "magiclantern").open("rb") as elf:
            symbols = ELFFile(elf).get_section_by_name(".symtab")
            for name in (
                "art_reloads",
                "art_errors",
                "art_bytes",
                "art_peak",
                "studio_rt_denied",
                "studio_rolls",
                "roll_data",
            ):
                item = symbols.get_symbol_by_name(name)
                if item and item[0]["st_size"] == 4:
                    fields[name] = (item[0]["st_value"], 4)
            # lab_diag starts with heap, largest region and small heap.
            # 700D.115 CONFIG_MALLOC_STRUCT_V2 follows s16_runtime_monitor.
            diag = symbols.get_symbol_by_name("lab_diag")[0]["st_value"]
            fields.update(
                heap_free=(diag, 4),
                heap_max=(diag + 4, 4),
                small_free=(diag + 8, 4),
                heap_size=(0x4B910, 4),
                heap_used=(0x4B924, 4),
                heap_peak=(0x4B920, 4),
            )
        exercise(payload, fields, out, args)


if __name__ == "__main__":
    main()
