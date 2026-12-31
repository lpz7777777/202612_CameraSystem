#!/usr/bin/env python3
"""Test the automatic S15 path in a throwaway QEMU-only build.

WSL: python3 -B -u emulation/s15_auto.py
No hardware shutter exists in this QEMU model. An extra task supplies
the absent DCF metadata and shot events on the virtual SD only. The normal
watcher, JPEG worker, backup, thumbnail and publish code run unmodified
unless --publish-only is given, which substitutes a staged JPEG fixture
for the decoder, grading, and encoder steps to isolate filesystem behavior.
--fault publish makes just the final virtual rename fail in the FIO wrapper.
All modified sources and binaries live under one temporary WSL directory.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

import run
from s15_develop import WORK, STATE, PROGRESS, disk, observe, pillow, reference, require, virtual_body
from s9_menu_test import QuickBody
from s8_detect import dashboard

SHOT = "IMG_0001.JPG"
CAPTURE = r"""
/* Simulator-only task. This tree is discarded, never packaged for hardware. */
volatile int qtest_stage, qtest_free, qtest_cluster;
static void qtest_camera(void *unused)
{
    while (lab_stopping() || menu_shown || lab_active()!=1) msleep(100);
    struct card_info *c = get_shooting_card();
    qtest_stage = -1;
    if (!c || c!=get_ml_card() || c->drive_letter[0]!='B') return;
    const char *src = "B:/DCIM/100CANON/QTEST.JPG";
    const char *dst = "B:/DCIM/100CANON/IMG_0001.JPG";
    qtest_stage = -2;
    if (!lab_exists(src) || lab_exists(dst)) return;
    qtest_free = c->free_space_raw;
    qtest_cluster = c->cluster_size;
    extern void qtest_dcf(void);
    qtest_dcf();
    c->folder_number = 100;
    c->file_number = 0;
    pic_quality |= 0x10000;
    qtest_stage = 1;
    msleep(1100); /* real watcher must check the next pathname is vacant */
    studio_lab_job(1);
    qtest_stage = 2;
    FIO_RenameFile(src, dst);
    msleep(180);
    if (!lab_exists(dst) || lab_exists(src)) {qtest_stage = -3; return;}
    c->file_number = 1;
    studio_lab_job(0);
    qtest_stage = 3;
}
TASK_CREATE("qtest_shot",qtest_camera,0,0x1d,0x3000);
"""


def temporary_build(root, publish_only, fault, inject=None):
    build = os.environ.get("STUDIO_S15_RELEASE","s15")
    require(build in run.studio_since("s15"), "Unknown S15 variant")
    src = Path((WORK / (build+".path")).read_text().strip()).resolve()
    require(src.parent == WORK and src.name.startswith(build+"."), "Expected a local S15 source tree")
    tree = root / "tree"
    shutil.copytree(src, tree)
    model = tree / "platform/700D.115"
    arm = model / "build"
    payload = arm / "zip"
    require((arm/"autoexec.bin").read_bytes() == (payload/"autoexec.bin").read_bytes(),
            "Stale S15 zip tree")
    with (tree / "src/lab.inc").open("a") as f:
        f.write("\n" + CAPTURE)
    if fault in ("memory","transient"):
        lab = tree / "src/lab.inc"
        code = lab.read_text()
        tag = "    if (lab_abort(j->token) || !lab_reserve(&filter))" if build in run.studio_since("s21") else "    if (!lab_reserve(&filter))"
        require(code.count(tag)==1,"Unknown filter allocation")
        cond = "lab_diag.tries<1" if fault=="transient" else "1"
        lab.write_text(code.replace(tag, tag.replace("if (",f"if ({cond} || ",1)))
    if inject: inject(tree)
    if publish_only:
        lab = tree / "src/lab.inc"
        code = lab.read_text()
        start = code.index("static int lab_develop(struct lab_request *j)")
        end = code.index("static void lab_developer(", start)
        lab.write_text(code[:start] + """
static int lab_develop(struct lab_request *j)
{
    uint32_t size, bytes;
    char tmp[64],final[64];
    if (j->manual || !lab_destination(j->id,tmp,final) ||
        FIO_GetFileSize(j->path,&size) || FIO_GetFileSize("ML/FILM/QRESULT.JPG",&bytes))
        return 5;
    unsigned char *head=lab_dma();
    FILE *fp=FIO_OpenFile(j->path,O_RDONLY|O_SYNC);
    if (!head || !fp || FIO_ReadFile(fp,head,1024)!=1024) return 5;
    j->identity=lab_sum(2166136261u,head,1024);
    FIO_CloseFile(fp);free(head);
    FIO_RenameFile("ML/FILM/QRESULT.JPG",tmp);
    if (!lab_sized(tmp,bytes)) return 7;
    int result=lab_publish(j,tmp,final,size,bytes);
    if (result==3) studio_lab_progress=100;
    return result;
}
""" + code[end:])
    with (tree / "src/fio-ml.c").open("a") as f:
        f.write('\nvoid qtest_dcf(void) {memcpy(dcim_dir_suffix,"CANON",6);}\n')
    if fault == "publish":
        fio = tree / "src/fio-ml.c"
        code = fio.read_text()
        anchor = "    return _FIO_RenameFile(newSrc, newDst);"
        require(code.count(anchor) == 1, "Unknown FIO_RenameFile")
        fio.write_text("volatile int qtest_blocked;\n" + code.replace(anchor, """
    if (!strcmp(newSrc, "B:/ML/FILM/OUT/01000001.TMP") &&
        !strcmp(newDst, "B:/DCIM/100CANON/IMG_0001.JPG"))
    {
        ++qtest_blocked;
        return -1;
    }
""" + anchor))
    tools = WORK / "env/usr/bin"
    env = os.environ.copy()
    env.update(PATH=f"{tools}:{env['PATH']}", LD_LIBRARY_PATH=str(WORK / "env/usr/lib/x86_64-linux-gnu"))
    cmd = ["make", "-j6", "CONFIG_QEMU=n", "VERSION=700D.115-S15TEST",
           f"ARM_BINPATH={tools}", "build/autoexec.bin", "build/700D_115.sym"]
    result = subprocess.run(cmd, cwd=model, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode:
        print(result.stdout.decode(errors="replace")[-3000:])
        result.check_returncode()
    require((arm/"autoexec.bin").read_bytes() != (payload/"autoexec.bin").read_bytes(),
            "Temporary hook was not linked")
    shutil.copyfile(arm / "autoexec.bin", payload / "autoexec.bin")
    shutil.copyfile(arm / "700D_115.sym", payload / "ML/modules/700D_115.sym")
    sys.path.append(str(WORK / "env/usr/lib/python3/dist-packages"))
    from elftools.elf.elffile import ELFFile
    with (arm / "magiclantern").open("rb") as elf:
        symbols = ELFFile(elf).get_section_by_name(".symtab")
        fields = {k: (symbols.get_symbol_by_name(k)[0]["st_value"], 4) for k in
                  (STATE, PROGRESS, "qtest_stage", "qtest_free", "qtest_cluster",
                   "lab_shot_id", "lab_job_done", "lab_tail", "gui_state")}
        for name in ("lab_error","lab_head","lab_paused","qtest_pause","qtest_checkpoint","pview_total","pview_count","lab_viewing","qtest_p0","qtest_p1"):
            sym = symbols.get_symbol_by_name(name)
            if sym: fields[name]=(sym[0]["st_value"],4)
        if fault == "publish":
            fields["qtest_blocked"] = (symbols.get_symbol_by_name("qtest_blocked")[0]["st_value"], 4)
    return payload, fields


def thumb_fixture(jpeg):
    # Synthetic 4:2:2 thumbnail, padded by image detail instead of invalid
    # bytes after EOI. No camera or user photos are accepted by this script.
    program = """
import io, random, sys
from PIL import Image
src = Image.open(io.BytesIO(sys.stdin.buffer.read()))
thumb = Image.new('RGB', (160, 120))
rng = random.Random(700)
for y in range(120):
    for x in range(160):
        noise = rng.randint(-7, 7)
        rgb = src.getpixel((x*src.width//160, y*src.height//120))
        thumb.putpixel((x,y), tuple(max(0,min(255,c+noise)) for c in rgb))
thumb.save(sys.stdout.buffer, 'JPEG', quality=98, subsampling=1, progressive=False)
"""
    try:
        import PIL  # noqa: F401
        exe = sys.executable
    except ImportError:
        exe = "python.exe"
    return subprocess.check_output([exe, "-B", "-c", program], input=jpeg)


def no_jfif(data):
    return data[:2] + data[4 + int.from_bytes(data[4:6], "big"):] if data[2:4] == b"\xff\xe0" else data


def fixture(side):
    base = pillow(side=side)
    thumb = no_jfif(thumb_fixture(base))
    # TIFF header, IFD0 with orientation and ExifIFD, three Exif fields,
    # IFD1 with all six Canon thumbnail entries, two rational resolutions.
    entry = lambda tag, kind, value: struct.pack("<HHII", tag, kind, 1, value)
    def directory(items, nxt=0):
        return struct.pack("<H", len(items)) + b"".join(items) + struct.pack("<I", nxt)
    ex = 8 + 30
    second = ex + 42
    res = second + 78
    off = res + 16
    t = b"II" + struct.pack("<HI", 42, 8)
    t += directory([entry(0x112, 3, 1), entry(0x8769, 4, ex)], second)
    t += directory([entry(0xa001, 3, 1), entry(0xa002, 4, side*6), entry(0xa003, 4, side*4)])
    t += directory([entry(0x103, 3, 6), entry(0x11a, 5, res), entry(0x11b, 5, res + 8),
                    entry(0x128, 3, 2), entry(0x201, 4, off), entry(0x202, 4, len(thumb))])
    t += struct.pack("<IIII", 72, 1, 72, 1)
    require(len(t) == off, "IFD offsets")
    marker = b"Exif\x00\x00" + t + thumb
    jpeg = b"\xff\xd8\xff\xe1" + struct.pack(">H", len(marker)+2) + marker + no_jfif(base)[2:]
    return jpeg


def thumbnail(data):
    start = data.index(b"Exif\x00\x00") + 6
    offset, = struct.unpack_from("<I", data, start + 80 + 2 + 4*12 + 8)
    size, = struct.unpack_from("<I", data, start + 80 + 2 + 5*12 + 8)
    thumb = data[start + offset:start + offset + size]
    require(thumb.startswith(b"\xff\xd8") and thumb.endswith(b"\xff\xd9"), "Invalid EXIF thumbnail")
    return thumb


def verify(data, output, side):
    require(data != output and output[-2:] == b"\xff\xd9", "Missing developed image")
    for src, dst, size in ((data, output, [side*6, side*4]),
                           (thumbnail(data), thumbnail(output), [160, 120])):
        dims, colors = json.loads(pillow(src))
        shape, actual = json.loads(pillow(dst))
        require(src != dst and dims == shape == size, f"JPEG/thumbnail failed {size}")
        errors = [abs(a-b) for u,v in zip(reference(1, colors),actual) for a,b in zip(u,v)]
        mae = sum(errors)/len(errors)
        print(f"  {size}, Gold RGB MAE {mae:.2f} / 255", flush=True)
        require(mae < 4, "Mismatch against Gold 200 .CUB")


def simulate(payload, fields, out, args):
    data = pillow(side=args.side) if args.fault == "exif" else fixture(args.side)
    with virtual_body(payload) as folder:
        album = folder / "DCIM/100CANON"
        album.mkdir(parents=True)
        (album / "QTEST.JPG").write_bytes(data)
        disk(folder, "mcopy", "-so", album.parent, "::")
        if args.fault == "existing":
            stock = folder / "BACKUP/100CANON"
            stock.mkdir(parents=True)
            sentinel = b"Pre-existing backup must be left unchanged"
            (stock/SHOT).write_bytes(sentinel)
            disk(folder, "mcopy", "-so", stock.parent, "::ML/FILM/")
        if args.publish_only:
            staged = pillow(side=48)
            (folder / "QRESULT.JPG").write_bytes(staged)
            disk(folder, "mcopy", "-o", folder / "QRESULT.JPG", "::ML/FILM/")
        with observe(folder, out, fields) as (key, snap, read):
            QuickBody(key, snap).quick("menu", 0)
            key("spc", .95)
            snap("shelf")
            key("spc", 1.65)
            snap("gold")
            key("delete", 1.7)
            require(dashboard(snap("home")), "Did not leave the menu")
            start = time.monotonic()
            previous = None
            while True:
                info = read(*fields)
                if info != previous:
                    print(f"  {time.monotonic()-start:.1f}s", info, flush=True)
                    previous = info
                if info[STATE] >= 3 or time.monotonic()-start > args.timeout:
                    break
                if info["qtest_stage"] > 3:
                    break
                time.sleep(.6)
            snap("finished")
        dcim = out / "DCIM/100CANON"
        disk(folder, "mcopy", "-s", "::DCIM", out)
        disk(folder, "mcopy", "-s", "::ML/FILM", folder)
        film = folder / "FILM"
        backup = film / "BACKUP/100CANON" / SHOT
        print("  Virtual card:", [p.name for p in dcim.iterdir()],
              [str(p.relative_to(film)) for name in ("OUT", "BACKUP")
               for p in (film/name).rglob("*") if p.is_file()], flush=True)
        if backup.exists():
            shutil.copyfile(backup, out/"original.JPG")
        version = os.environ.get("STUDIO_S15_RELEASE","s15")
        log = film / (version.upper()+".LOG" if version in run.studio_since("s18") else "S15.LOG")
        if log.exists():
            print("Guest status:",log.read_text().strip(),flush=True)
            shutil.copyfile(log,out/log.name)
        if args.fault=="transient":
            require("E00 state=3 pct=100" in log.read_text() and "tries=1" in log.read_text(),
                    "Temporary workspace issue was not retried")
        elif args.fault:
            code = {"publish":77,"existing":75,"exif":53,"memory":65}[args.fault]
            if args.fault=="memory":
                require("tries=2" in log.read_text(),"Memory retries not bounded")
            require(info["lab_error"] == code and log.is_file() and f"E{code} " in log.read_text(),
                    f"Stage or failure log missing {info}")
            require(info["qtest_stage"] == 3 and info[STATE] == ({"exif":5,"memory":6}.get(args.fault,7)),
                    f"Unexpected failure status {info}")
            require((dcim/SHOT).read_bytes() == data, "Lost or modified source after failure")
            if args.fault == "existing":
                require(backup.read_bytes() == sentinel, "Existing backup overwritten")
            else:
                require(not backup.exists(), "Unexpected leftover backup after recovery")
            if args.fault == "publish":
                require(info["qtest_blocked"] == 1, "Expected exactly one failed publish attempt")
            require(not any((film/"OUT").iterdir()), "Stale temporary files")
            print("PASS", args.fault, "rejected, original preserved, no partial output")
            return
        require(info[STATE] == 3 and info[PROGRESS] == 100 and info["qtest_stage"] == 3,
                f"Automatic path failed {info}")
        require(backup.read_bytes() == data, "Original changed or lost")
        require(not any((film/"OUT").iterdir()), "Staged file remained after publishing")
        if args.publish_only:
            require((dcim/SHOT).read_bytes() == staged, "Staged JPEG mismatch")
            print("PASS synthetic shot, real watcher and both cross-directory renames (no grading)")
        else:
            verify(data, (dcim/SHOT).read_bytes(), args.side)
            print("PASS synthetic shot, real watcher, thumbnail and both cross-directory renames")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--side", type=int, choices=(48, 120, 288, 864), default=120)
    parser.add_argument("--timeout", type=int, default=40)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish-only", action="store_true")
    mode.add_argument("--fault", choices=("publish", "existing", "exif","memory","transient"))
    args = parser.parse_args()
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    root = run.PROJECT / "private/emulation"
    root.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="s15-auto-", dir=root))
    print(out, flush=True)
    with tempfile.TemporaryDirectory(prefix="auto-qemu-", dir=WORK) as tmp:
        payload, fields = temporary_build(Path(tmp), args.publish_only, args.fault)
        simulate(payload, fields, out, args)


if __name__ == "__main__":
    main()
