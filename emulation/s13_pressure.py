#!/usr/bin/env python3
"""S13 private QEMU test: deny every PIN, leave resident code alone.

Run with --baseline private/emulation/s13-auto-.../DCIM/100CANON/IMG_0001.JPG
from a successful, uninterrupted s13_auto.py --side 864 on the same build.
All extra C probes live inside the throwaway tree. The burst and synthetic
Canon-menu signal are unchanged from s13_queue.py. Only mem.c gets the
allocation fault and lifetime counters. The release and physical SD are
never opened for writing.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

sys.dont_write_bytecode = True
import s13_auto as camera
import s13_queue as queue
from s13_auto import (WORK, STATE, PROGRESS, run, fixture, temporary_build,
                      require, virtual_body, disk, observe, QuickBody, dashboard,
                      pillow, reference)

PROBES = ("lab_error", "pin_denied", "lab_live", "large_started", "large_dropped",
          "all_returned", "started_paused", "shoot_grants")
WATCH = (STATE, PROGRESS, "lab_head", "lab_tail", "lab_paused", "qtest_stage",
         "qtest_pause", "qtest_checkpoint", "qtest_p0", "qtest_p1", "pview_total")
# Only 5184x3456 uses a filter workspace over 1,000,000 bytes. Neither
# the other three fixtures nor the thumbnail, DMA or codec does.
COUNTERS = r"""
extern volatile int qtest_pause;
volatile unsigned pin_denied, lab_live, large_started, large_dropped;
volatile unsigned all_returned, started_paused, shoot_grants;
"""
ON_ALLOC = r"""
    if ((flags & MEM_LAB) && !(flags & MEM_LAB_CODE))
    {
        ++lab_live;
        if (allocator_index == 2) ++shoot_grants;
        if (len >= 1000000u) {
            ++large_started;
            if (qtest_pause) ++started_paused;
        }
    }
"""
ON_FREE = r"""
    if ((flags & MEM_LAB) && !(flags & MEM_LAB_CODE))
    {
        --lab_live;
        if (qtest_pause && len >= 1000000) ++large_dropped;
        if (qtest_pause && large_dropped && !lab_live) all_returned = 1;
    }
"""


def inject(tree):
    queue.inject(tree)
    # Do not redefine qtest_checkpoint as "reopened": no CTX is expected.
    # The stock burst task's bounded wait gives the worker time to drain.
    source = tree/"src"
    pause = (source/"pause.inc").read_text()
    lab = (source/"lab.inc").read_text()
    require("qtest_pause ||" in pause and "qtest_checkpoint++" in pause and
            "!qtest_pause &&" in lab and "LAB_REOPEN" in pause,
            "Expected S13 menu signal, checkpoint probe and reopen fallback")
    path = source/"mem.c"
    code = path.read_text()
    pin = "    if (flags & MEM_LAB_PIN)\n    {"
    require("if (flags & MEM_LAB_CODE)" in code and
            code.index("if (flags & MEM_LAB_CODE)") < code.index(pin),
            "Expected an independent resident-code allocator")
    edits = (
        ("static void *memcheck_malloc(", COUNTERS + "\nstatic void *memcheck_malloc("),
        (pin, pin + "\n        ++pin_denied;\n        return -1; /* QEMU test only */"),
        ("    alloc_total += len;", "    alloc_total += len;\n" + ON_ALLOC),
        ("    alloc_total -= len;", "    alloc_total -= len;\n" + ON_FREE),
    )
    for old,new in edits:
        require(code.count(old)==1, f"Unknown S13 allocator anchor {old!r}")
        code = code.replace(old,new)
    path.write_text(code)


def extra_fields(payload, fields):
    # temporary_build has installed the same local pyelftools it used.
    from elftools.elf.elffile import ELFFile
    with (payload.parent/"magiclantern").open("rb") as binary:
        symbols = ELFFile(binary).get_section_by_name(".symtab")
        for name in PROBES:
            items = symbols.get_symbol_by_name(name)
            require(items and len(items)==1 and items[0]["st_size"]==4,
                    f"Missing temporary ELF probe {name}")
            fields[name] = (items[0]["st_value"],4)
    require(all(k in fields for k in WATCH), "Missing queue or pause probe")


def monitor(folder,out,fields,timeout):
    with observe(folder,out,fields) as (key,snap,read):
        QuickBody(key,snap).quick("menu",0)
        key("spc",.95)
        key("spc",1.65)
        key("delete",1.6)
        require(dashboard(snap("home")), "Did not leave the menu")
        start = time.monotonic()
        prev = None
        paused = False
        while True:
            info = read(*WATCH,*PROBES)
            elapsed = time.monotonic()-start
            if info!=prev:
                print(f"{elapsed:.2f}s",info,flush=True)
                prev=info
            if info["qtest_pause"] and info["all_returned"] and not paused:
                snap("released")
                paused=True
            if ((info[STATE]==3 and info["pview_total"]==4) or
                    info["qtest_stage"] in (40,41,42) or 4<=info[STATE]<=10):
                break
            if elapsed>timeout:
                snap("timeout")
                raise RuntimeError(f"Pressure test timed out {info}")
            time.sleep(.16)
        snap("finished")
        require(info[STATE]==3 and info[PROGRESS]==100 and info["lab_head"]==4 and
                info["lab_tail"]==4 and info["pview_total"]==4 and
                info["qtest_stage"]==5 and 0<info["qtest_p0"]<99 and
                not info["qtest_pause"] and not info["lab_paused"] and not info["lab_error"],
                f"Burst or resume failed {info}")
        require(info["pin_denied"]>0 and info["large_started"]==2 and
                info["large_dropped"]==1 and info["all_returned"]==1 and
                info["started_paused"]==0 and not info["lab_live"] and
                not info["qtest_checkpoint"], f"Wrong allocation or release sequence {info}")
        return info


def verify_images(folder,out,first,small,old,baseline):
    # Only the closed, disposable QEMU image is read here.
    export=folder/"export"
    export.mkdir()
    disk(folder,"mcopy","-s","::DCIM",out)
    disk(folder,"mcopy","-s","::ML/FILM",export)
    album=out/"DCIM/100CANON"
    film=export/"FILM"
    back=film/"BACKUP/100CANON"
    images = {f"IMG_{i:04d}.JPG" for i in (1,2,4,5)}
    require({f.name for f in album.iterdir()}==images|{"IMG_0003.JPG"},
            "Unexpected DCF entry or unconsumed shutter fixture")
    require({f.name for f in back.iterdir()}==images,"Missing or spurious backup")
    require((album/"IMG_0003.JPG").read_bytes()==old,"Existing image in gap overwritten")
    require(not any((film/"OUT").iterdir()) and
            not any(p.suffix.upper() in (".TMP",".CTX") for p in film.rglob("*")),
            "Stale partial image or checkpoint")
    lines = (film/"S13.LOG").read_text(encoding="ascii").splitlines()
    (out/"S13.LOG").write_text("\n".join(lines)+"\n")
    require(len(lines)==len(images),f"Expected one diagnostic per queued job: {lines}")
    for name,line in zip(sorted(images),lines):
        restart = "1" if name==camera.SHOT else "0"
        require(name in line and " E00 " in line and " pool=3 " in line and
                ("reopen="+restart) in line.split(), f"Unexpected fallback log: {line}")
    for name in images:
        original = first if name==camera.SHOT else small
        require((back/name).read_bytes()==original,f"Source backup changed for {name}")
    developed=(album/camera.SHOT).read_bytes()
    require(developed==baseline,"Reopened frame differs from uninterrupted S13 output")
    camera.verify(first,developed,864)
    dims,values=json.loads(pillow(small))
    target=list(reference(2,values))
    for name in sorted(images-{camera.SHOT}):
        result=(album/name).read_bytes()
        shape,actual=json.loads(pillow(result))
        err=sum(abs(a-b) for u,v in zip(target,actual) for a,b in zip(u,v))/72
        require(result!=small and dims==shape and err<4,f"Wrong stock for {name}: {err}")
        require(camera.thumbnail(result)!=camera.thumbnail(small),f"Old thumbnail for {name}")
    return hashlib.sha256(developed).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline",type=Path,required=True)
    parser.add_argument("--timeout",type=int,default=150)
    args=parser.parse_args()
    root=(run.PROJECT/"private/emulation").resolve()
    source=args.baseline.resolve(strict=True)
    require(root in source.parents and source.is_file(),"Use the private S13 QEMU baseline")
    baseline=source.read_bytes()
    first,small=fixture(864),fixture(120)
    require(first!=baseline and camera.thumbnail(first)!=camera.thumbnail(baseline),
            "Baseline was not successfully developed")
    libs=run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    out=Path(tempfile.mkdtemp(prefix="s13-pressure-",dir=root))
    print(out,flush=True)
    with tempfile.TemporaryDirectory(prefix="s13-pressure-",dir=WORK) as tmp:
        payload,fields=temporary_build(Path(tmp),False,None,inject)
        extra_fields(payload,fields)
        with virtual_body(payload) as folder:
            album=folder/"DCIM/100CANON"
            album.mkdir(parents=True)
            old=b"untouched DCF sentinel"
            (album/"QTEST.JPG").write_bytes(first)
            (album/"IMG_0003.JPG").write_bytes(old)
            for i in (2,4,5):
                (album/f"TEST{i}.JPG").write_bytes(small)
            disk(folder,"mcopy","-so",album.parent,"::")
            info=monitor(folder,out,fields,args.timeout)
            digest=verify_images(folder,out,first,small,old,baseline)
    report={"baseline":str(source.relative_to(root)), "output_sha256":digest,
            "guest":info, "backup_count":4, "unchanged_gap":True, "stale_files":0}
    (out/"result.json").write_text(json.dumps(report,indent=2)+"\n")
    print("PASS forced PIN denial, release, exact reopen, burst, gap and four backups",digest)


if __name__=="__main__":
    main()
