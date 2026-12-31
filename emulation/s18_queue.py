#!/usr/bin/env python3
"""Run the S16 burst/checkpoint fixture against S18's native-playback build.

WSL: python3 -B -u emulation/s18_queue.py [--borrow-dma]

All hooks live in a disposable build. Only the private virtual SD receives
test files. The CR2 is a byte sentinel, not a test of Canon's RAW decoder.
"""
import argparse
import json
import os
from pathlib import Path
import tempfile
import time

import s15_auto as camera
from s15_auto import (WORK, STATE, PROGRESS, QuickBody, dashboard, disk, fixture,
                      observe, pillow, reference, require, run, virtual_body)
import s16_runtime_queue


NEW = (1, 2, 4, 5)
OLD = b"untouched DCF sentinel"
RAW = b"unchanged paired CR2 sentinel" * 64


def inject(tree, borrow_dma):
    s16_runtime_queue.inject(tree)
    lab = tree / "src/lab.inc"
    code = lab.read_text()
    quality = "    pic_quality |= 0x10000;"
    capture = "    FIO_RenameFile(src, dst);"
    require(code.count(quality) == code.count(capture) == 1, "Unexpected shot fixture")
    lab.write_text(code.replace(quality, "    pic_quality = PICQ_RAW_JPG_LARGE_FINE;")
                   .replace(capture, '    FIO_RenameFile("B:/DCIM/100CANON/QTEST.CR2", '
                            '"B:/DCIM/100CANON/IMG_0001.CR2");\n' + capture))
    if borrow_dma:
        mem = tree / "src/mem.c"
        code = mem.read_text()
        tag = "    if (flags & MEM_LAB_PIN)"
        require(code.count(tag) == 1, "Unknown MEM_LAB_PIN allocator")
        ticket = "size>4096 && " if "ticket_version" in lab.read_text() else ""
        mem.write_text(code.replace(tag, "    if ("+ticket+"needs_dma && (flags & MEM_LAB_PIN)) return -1;\n" + tag))


def shoot(folder, out, fields, timeout):
    require(not {"lab_viewing", "pview_total", "pview_count"}.intersection(fields),
            "Private viewer still linked")
    with observe(folder, out, fields) as (key, snap, read):
        QuickBody(key, snap).quick("menu", 0)
        key("spc", .95)
        key("spc", 1.65)
        key("delete", 1.6)
        require(dashboard(snap("home")), "Did not return to standby")
        start = time.monotonic()
        prev = None
        waiting = False
        while True:
            info = read(STATE, PROGRESS, "lab_head", "lab_tail", "lab_error",
                        "qtest_stage", "qtest_checkpoint", "qtest_p0", "qtest_p1")
            if info != prev:
                print(f"{time.monotonic()-start:.1f}s", info, flush=True)
                prev = info
            if not waiting and info["lab_tail"] == 4 and info["lab_head"] == 1:
                snap("waiting")
                waiting = True
            if info[STATE] >= 3 or info["qtest_stage"] > 5 or time.monotonic()-start > timeout:
                break
            time.sleep(.16)
        snap("finished")
        require(info[STATE] == 3 and info[PROGRESS] == 100 and info["lab_error"] == 0 and
                info["lab_tail"] == info["lab_head"] == len(NEW) and
                info["qtest_stage"] == 5 and info["qtest_checkpoint"] == 1 and
                0 < info["qtest_p0"] <= info["qtest_p1"] < 100, f"Queue/checkpoint failure: {info}")


def check_second_stock(src, dst):
    for a, b, size in ((src, dst, [720, 480]),
                       (camera.thumbnail(src), camera.thumbnail(dst), [160, 120])):
        dims, colors = json.loads(pillow(a))
        shape, actual = json.loads(pillow(b))
        errors = [abs(x-y) for u, v in zip(reference(2, colors), actual)
                  for x, y in zip(u, v)]
        mae = sum(errors)/len(errors)
        require(a != b and dims == shape == size and mae < 4,
                f"Wrong burst image or thumbnail: {shape}, MAE {mae}")


def verify(folder, out, first, small, args):
    disk(folder, "mcopy", "-s", "::DCIM", out)
    disk(folder, "mcopy", "-s", "::ML/FILM", folder)
    album = out / "DCIM/100CANON"
    film = folder / "FILM"
    back = film / "BACKUP/100CANON"
    require(not (film/"PV").exists() and not list(film.rglob("PV*.BIN")), "Preview cache created")
    require(not list((film/"OUT").iterdir()), "Stale output or checkpoint")
    require((album/"IMG_0003.JPG").read_bytes() == OLD, "Prior image changed")
    require((album/"IMG_0001.CR2").read_bytes() == RAW, "Paired RAW changed")
    names = {f"IMG_{n:04}.JPG" for n in NEW}
    require({p.name for p in back.iterdir()} == names, "Unexpected/missing backups")
    require({p.name for p in album.iterdir()} == names | {"IMG_0003.JPG", "IMG_0001.CR2"},
            "Unexpected or missing DCIM files")
    log = (film/(os.environ["STUDIO_S15_RELEASE"].upper()+".LOG")).read_text()
    (out/(os.environ["STUDIO_S15_RELEASE"].upper()+".LOG")).write_text(log)
    lines = log.splitlines()
    require(len(lines) == len(NEW), f"Expected one record per shot: {lines}")
    for i, line in zip(NEW, lines):
        name = f"IMG_{i:04}.JPG"
        stock = 1 if i == 1 else 2
        require(f"{name} film={stock:02} E00 state=3 pct=100" in line, f"Unexpected job: {line}")
        require(f" paired={int(i == 1)} " in line, f"Wrong CR2 pairing: {line}")
        if args.borrow_dma:
            require("pool=2 tries=0 reopen=0" in line, f"DMA-only fallback failed: {line}")
        require((back/name).read_bytes() == (first if i == 1 else small), f"Backup changed: {name}")
        result = (album/name).read_bytes()
        if i == 1:
            if args.baseline:
                require(result == args.baseline.read_bytes(), "Output differs from uninterrupted render")
            camera.verify(first, result, 864)
        else:
            check_second_stock(small, result)
    print("PASS four jobs, checkpoint, late notification, gap, two recipes, embedded thumbnails, "
          "RAW and four backups intact, no PV" + (", borrowed DMA" if args.borrow_dma else ""))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--borrow-dma", action="store_true", help="Reject only pinned DMA pages")
    parser.add_argument("--baseline", type=Path, help="Uninterrupted S18 full-size fixture output")
    parser.add_argument("--timeout", type=int, default=150)
    args = parser.parse_args()
    version = os.environ.setdefault("STUDIO_S15_RELEASE", "s18")
    require(version in run.studio_since("s18"), "Requires S18 or later")
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    root = run.PROJECT / "private/emulation"
    root.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix=version+"-queue-", dir=root))
    print(out, flush=True)
    with tempfile.TemporaryDirectory(prefix=version+"-queue-", dir=WORK) as tmp:
        payload, fields = camera.temporary_build(Path(tmp), False, None,
                                                 lambda tree: inject(tree, args.borrow_dma))
        with virtual_body(payload) as folder:
            album = folder / "DCIM/100CANON"
            album.mkdir(parents=True)
            first, small = fixture(864), fixture(120)
            (album/"QTEST.JPG").write_bytes(first)
            (album/"QTEST.CR2").write_bytes(RAW)
            (album/"IMG_0003.JPG").write_bytes(OLD)
            for n in NEW[1:]:
                (album/f"TEST{n}.JPG").write_bytes(small)
            disk(folder, "mcopy", "-so", album.parent, "::")
            shoot(folder, out, fields, args.timeout)
            verify(folder, out, first, small, args)


if __name__ == "__main__":
    main()
