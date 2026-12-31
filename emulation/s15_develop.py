#!/usr/bin/env python3
"""Exercise production S15's in-camera JPEG worker on a disposable 700D.

WSL: python3 -B -u emulation/s15_develop.py
Runs the real firmware and menu. The 700D MPU cannot emulate a capture,
so the source is a synthetic baseline JPEG in ML/FILM/INPUT.JPG.
No host writes to a mounted guest FAT volume, no physical cards.
"""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import run
from s4_reboot import virtual_body
from s8_detect import dashboard
from s9_menu_test import QuickBody
from s10_write_test import WORK, observe
from studio_check import require

STATE, PROGRESS = "studio_lab_state", "studio_lab_progress"
STATUS = ("idle", "queued", "processing", "success", "LUT", "JPEG", "memory", "write", "cancel")


def codec():
    """Pillow can run under WSL or the existing Windows Python installation."""
    from PIL import Image, ImageStat
    data = sys.stdin.buffer.read()
    if not data:
        # Six columns of warm/cool, saturated, secondary and neutral steps.
        colors = [(115, 82, 68), (194, 150, 130), (98, 122, 157), (87, 108, 67),
                  (133, 128, 177), (103, 189, 170), (214, 126, 44), (80, 91, 166),
                  (193, 90, 99), (94, 60, 108), (157, 188, 64), (224, 163, 46),
                  (56, 61, 150), (70, 148, 73), (175, 54, 60), (231, 199, 31),
                  (187, 86, 149), (8, 133, 161)] + [(x,) * 3 for x in (0, 48, 96, 145, 202, 255)]
        side = int(sys.argv[2])
        image = Image.new("RGB", (side * 6, side * 4))
        for i, color in enumerate(colors):
            x, y = (i % 6) * side, (i // 6) * side
            image.paste(color, (x, y, x + side, y + side))
        image.save(sys.stdout.buffer, "JPEG", quality=97, progressive=False, subsampling=1)
        return
    with Image.open(io.BytesIO(data)) as image:
        if image.format != "JPEG" or image.mode != "RGB" or image.info.get("progressive"):
            raise ValueError("Expected a baseline RGB JPEG")
        image.load()
        side = min(image.width // 6, image.height // 4)
        colors = []
        for i in range(24):
            x, y = (2*(i % 6) + 1) * image.width // 12, (2*(i // 6) + 1) * image.height // 8
            box = (x - side//4, y - side//4, x + side//4, y + side//4)
            colors.append(ImageStat.Stat(image.crop(box)).mean)
        print(json.dumps([image.size, colors]))


def pillow(data=b"", side=120):
    try:
        import PIL  # noqa: F401
        exe, script = sys.executable, __file__
    except ImportError:
        exe = "python.exe"
        script = subprocess.check_output(["wslpath", "-w", Path(__file__).resolve()], text=True).strip()
    return subprocess.check_output([exe, "-B", script, "--codec", str(side)], input=data)


def samples(jpeg, side):
    require(jpeg[:2] == b"\xff\xd8" and jpeg[-2:] == b"\xff\xd9", "JPEG SOI/EOI")
    size, colors = json.loads(pillow(jpeg))
    require(size == [side * 6, side * 4], f"JPEG 尺寸异常 {size}")
    return colors


def reference(stock, inputs):
    # Evaluate the original desktop cube, independently of the binary pack.
    # Tetrahedral interpolation, R fastest. Flat patch centres avoid halo
    # and edge sharpening. Grain and JPEG quantisation allow a small error.
    path = run.PROJECT / f"firmware/s11/color/pack/ORIGINAL/{stock:02d}.CUB"
    rows = path.read_text(encoding="ascii").splitlines()[6:]
    require(len(rows) == 33**3, f"原始 LUT 维度 {stock}")
    for rgb in inputs:
        coords = [c * 32 / 255 for c in rgb]
        base = [min(31, int(v)) for v in coords]
        i = base[0] + 33*base[1] + 1089*base[2]
        steps = sorted(((v - b, s) for v, b, s in zip(coords, base, (1, 33, 1089))), reverse=True)
        remaining = 1.
        color = [0., 0., 0.]
        for frac, step in [*steps, (0., 0)]:
            row = rows[i].split()
            for c in range(3):
                color[c] += float(row[c]) * (remaining - frac) * 255
            remaining, i = frac, i + step
        yield color


def layout(release):
    sys.path.append(str(WORK / "env/usr/lib/python3/dist-packages"))
    from elftools.elf.elffile import ELFFile
    arm = Path((WORK / "s15.path").read_text().strip()) / "platform/700D.115/build"
    require((arm / "autoexec.bin").read_bytes() == (release / "autoexec.bin").read_bytes(),
            "ELF 和发布包不是同一构建")
    fields = {}
    with (arm / "magiclantern").open("rb") as binary:
        sym = ELFFile(binary).get_section_by_name(".symtab")
        for name in (STATE, PROGRESS):
            matches = sym.get_symbol_by_name(name)
            require(matches and len(matches) == 1 and matches[0]["st_size"] == 4, name)
            fields[name] = (matches[0]["st_value"], 4)
    return fields


def disk(folder, command, *args):
    sd = folder / "sd.img"
    with sd.open("rb") as f:
        offset = int.from_bytes(f.read(512)[454:458], "little") * 512
    subprocess.run([run.MCOPY.parent / command, "-i", f"{sd}@@{offset}", *args],
                   check=True, stdin=subprocess.DEVNULL)


def develop(key, snap, read, label, expected, timeout):
    before = read(STATE)[STATE]
    start = time.monotonic()
    key("z", .035)
    busy = False
    last = -1
    while True:
        info = read(STATE, PROGRESS)
        state, progress = info[STATE], info[PROGRESS]
        require(0 <= progress <= 100 and state < len(STATUS), f"{label} 状态异常 {info}")
        elapsed = time.monotonic() - start
        if state in (1, 2):
            busy = True
            if state == 2 and progress // 25 > last:
                last = progress // 25
                print(f"  {label} {progress}% ({elapsed:.2f}s)", flush=True)
        if state >= 3 and (busy or before != state or elapsed > 1.0):
            # A tiny job may finish between polls. The final directory check
            # also requires the correct new numbered JPEG for every request.
            snap(label)
            require(state == expected and (state != 3 or progress == 100),
                    f"{label}: {STATUS[state]} {progress}% (expected {STATUS[expected]})")
            print(f"  {label} {STATUS[state]} {elapsed:.2f}s", flush=True)
            return
        if elapsed >= timeout:
            snap(label + "-timeout")
            raise RuntimeError(f"{label} 冲洗超时 {info}")
        time.sleep(.10)


def check_files(folder, out, src, expected, side, sentinel=None):
    # Call after graceful F10 shutdown. Export from the private sd.img only.
    export = folder / out.name
    export.mkdir()
    disk(folder, "mcopy", "-s", "::ML/FILM", export)
    film = export / "FILM"
    require((film / "INPUT.JPG").read_bytes() == src, "输入样片被改写")
    generated = {p.name.upper(): p.read_bytes() for p in (film / "OUT").glob("*") if p.is_file()}
    for name, data in generated.items():
        (out / name).write_bytes(data)
    require(not list(film.rglob("*.[Tt][Mm][Pp]")), "遗留临时文件")
    if sentinel:
        require(generated.pop(sentinel, None) == src, "覆盖了同名已有照片")
    require(set(generated) == set(expected), f"成片文件名不符 {list(generated)} vs {expected}")
    if not expected:
        return
    inputs = samples(src, side)
    for name, stock in expected.items():
        got = samples(generated[name], side)
        errs = [abs(a-b) for row, target in zip(got, reference(stock, inputs))
                for a, b in zip(row, target)]
        mae = sum(errs) / len(errs)
        print(f"  {name} | 24 patch RGB MAE {mae:.2f}, max {max(errs):.2f}", flush=True)
        require(mae < 3 and max(errs) < 10, f"{name} 与原始 LUT 不符")


def exercise(build, fields, root, test, src, args):
    with virtual_body(build) as folder:
        sentinel = None
        if test == "missing":
            disk(folder, "mdel", "::ML/FILM/01.BIN")
            sentinel = "02000001.JPG"
            preexisting = folder / "OUT"
            preexisting.mkdir()
            (preexisting / sentinel).write_bytes(src)
            disk(folder, "mcopy", "-so", preexisting, "::ML/FILM/")
        for case in ([test, "repaired"] if test == "invalid" else [test]):
            out = root / case
            out.mkdir()
            current = src
            if case == "invalid":
                # Keep SOI, EOI, file size and frame dimensions. Damage a
                # Huffman table length so only a real decoder can reject it.
                i = src.index(b"\xff\xc4") + 2
                current = src[:i] + b"\x00\x01" + src[i+2:]
            (out / "INPUT.JPG").write_bytes(current)
            disk(folder, "mcopy", "-o", out / "INPUT.JPG", "::ML/FILM/")
            expected = {}
            print("START", case, flush=True)
            with observe(folder, out, fields) as (key, snap, read):
                QuickBody(key, snap).quick("menu", 0)
                key("spc", .95)
                snap("gold")
                require(read(STATE)[STATE] == 0, "启动时自动执行了冲洗")
                def trigger(stock, n=1, status=3):
                    name = f"{stock:02d}{n:06d}"
                    develop(key, snap, read, name, status, args.timeout)
                    if status == 3:
                        expected[name + ".JPG"] = stock
                if case == "missing":
                    trigger(1, status=4)
                    key("bracket_right")
                    trigger(2, 2)  # recover on same boot; skip existing name
                elif case == "invalid":
                    trigger(1, status=5)
                else:
                    trigger(1)
                    if case == "all":
                        trigger(1, 2)
                        for stock in range(2, args.stocks + 1):
                            key("bracket_right", .65)
                            trigger(stock)
                key("delete", 1.6)
                require(dashboard(snap("closed")), "退出未返回仪表")
            check_files(folder, out, current, expected, args.side, sentinel)
            print("PASS", case, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("all", "missing", "invalid"),
                        help="all runs the normal multi-stock case only")
    parser.add_argument("--stocks", type=int, choices=range(1, 11), default=10)
    parser.add_argument("--side", type=int, choices=(48, 120, 288, 864), default=120,
                        help="Patch width. Default frame is 720x480, 864 makes 5184x3456.")
    parser.add_argument("--timeout", type=int, default=120, help="Per-job timeout in seconds")
    args = parser.parse_args()
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    release = run.PROJECT / "build/700D.115-s15"
    fields = layout(release)
    source = pillow(side=args.side)
    root = run.PROJECT / "private/emulation"
    root.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="s15-develop-", dir=root))
    print(out, flush=True)
    for test in ([args.only] if args.only else ["all", "missing", "invalid"]):
        exercise(release, fields, out, test, source, args)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--codec"]:
        codec()
    else:
        main()
