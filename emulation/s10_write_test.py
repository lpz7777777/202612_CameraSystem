#!/usr/bin/env python3
"""Exercise S10's real quick-control writes in the local 700D emulator.

WSL: STUDIO_S15_RELEASE=s22 python3 -B -u emulation/s10_write_test.py

Uses the exact autoexec.bin built by tools/build.sh (default s10) and a disposable
card. Read only ML's published property fields inside this QEMU process.
Never derive a pass from popup text, a moving cursor or a changed image.
No ROM addresses, injection, instrumented build or physical card required.
"""
import argparse
from contextlib import contextmanager
import os
import struct
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

import run
from s4_reboot import boot, virtual_body
from s8_detect import dashboard
from studio_check import require

WORK = Path.home() / "ml700d-work"


def parameter_release():
    """Get one matching Studio executable and ELF for a disposable camera."""
    version = os.environ.get("STUDIO_S15_RELEASE", "s10")
    require(version in run.studio_since("s10"), "Requires S10 or later")
    build = run.BUILDS[version]
    tree = Path((WORK/(version + ".path")).read_text().strip())
    return version, build, layout(build, tree)


def layout(release, tree):
    """Locate ML property globals from the matching ELF, including ABI padding."""
    sys.path.append(str(WORK / "env/usr/lib/python3/dist-packages"))
    from elftools.elf.elffile import ELFFile

    build = tree / "platform/700D.115/build"
    require((build / "autoexec.bin").read_bytes() == (release / "autoexec.bin").read_bytes(),
            "构建目录与虚拟卡启动文件不一致，请先重新生成对应版本")
    with (build / "magiclantern").open("rb") as binary:
        sym = ELFFile(binary).get_section_by_name(".symtab")
        symbols = {item.name: item["st_value"] for item in sym.iter_symbols() if item.name}
        styles_size = sym.get_symbol_by_name("picstyle_settings")[0]["st_size"]
    with (build / "lens.o").open("rb") as obj:
        dwarf = ELFFile(obj).get_dwarf_info()
        lens = next(die for cu in dwarf.iter_CUs() for die in cu.iter_DIEs()
                    if die.tag == "DW_TAG_structure_type" and
                    "DW_AT_name" in die.attributes and
                    die.attributes["DW_AT_name"].value == b"lens_info" and
                    die.has_children)
        offsets = {m.attributes["DW_AT_name"].value.decode():
                   m.attributes["DW_AT_data_member_location"].value
                   for m in lens.iter_children() if m.tag == "DW_TAG_member"}
    fields = {k: (symbols["lens_info"] + offsets[k], width) for k, width in (
        ("raw_iso", 1), ("raw_aperture", 1), ("raw_shutter", 1), ("raw_picstyle", 1),
        ("raw_aperture_min", 1), ("raw_aperture_max", 1),
        ("wb_mode", 4), ("ae", 4), ("lens_exists", 1), ("wbs_ba", 1), ("wbs_gm", 1))}
    for k in ("shooting_mode", "studio_pop_wb_ph", "drive_mode", "af_mode", "pic_quality",
              "studio_slots", "studio_film_record", "studio_film_verified"):
        fields[k] = (symbols[k], 4)
    fields["picstyle_settings"] = (symbols["picstyle_settings"], styles_size)
    return fields


@contextmanager
def observe(folder, screens, fields, label="body"):
    # s4_reboot.boot owns the child process and its lifetime. Keep its key
    # and snapshot interface, adding a read-only observer of that same guest.
    frame = run.frame
    proc = None

    def capture(child, *args, **kwargs):
        nonlocal proc
        proc = child
        return frame(child, *args, **kwargs)

    def read(*names):
        values = {}
        for name in names:
            address, width = fields[name]
            f = folder / (name + ".raw")
            f.unlink(missing_ok=True)
            run.send(proc, f"pmemsave 0x{address:x} {width} {f.name}")
        # The monitor handles commands in order. The next frame certifies that
        # all tiny per-field readouts above have finished.
        frame(proc, folder)
        for name in names:
            data = (folder / (name + ".raw")).read_bytes()
            require(len(data) == fields[name][1], f"读取 {name} 长度不匹配")
            values[name] = int.from_bytes(data, "little", signed=name in ("ae", "wbs_ba", "wbs_gm"))
        return values

    with patch.object(run, "frame", capture), boot(folder, screens, label) as (key, snap, _):
        yield key, snap, read


WATCH = ("raw_iso", "raw_shutter", "raw_aperture", "raw_picstyle", "studio_pop_wb_ph",
         "drive_mode", "ae", "wbs_ba", "wbs_gm", "af_mode", "pic_quality", "shooting_mode")


# S22's ring contains 64 four-word records. Use the live ELF symbols; the
# old versions have no ring and their property tests remain independent.
FIELD_ID = {"iso": 0, "wb": 1, "drive": 4, "ec": 5, "style": 6, "tv": 8}


def trace_fields(version, fields):
    from elftools.elf.elffile import ELFFile
    require(version in run.studio_since("s22"), "Event tracing needs S22 or later")
    tree = Path((WORK / (version + ".path")).read_text().strip())
    build = tree / "platform/700D.115/build"
    require((build / "autoexec.bin").read_bytes() == (run.BUILDS[version] / "autoexec.bin").read_bytes(),
            "Trace ELF differs from release")
    with (build / "magiclantern").open("rb") as binary:
        symbols = ELFFile(binary).get_section_by_name(".symtab")
        for key, size in (("rt_samples", 64*16), ("rt_next", 4), ("pop_pending", 4), ("pop_error", 4)):
            matches = symbols.get_symbol_by_name(key)
            require(matches and len(matches)==1 and matches[0]["st_size"]==size,
                    "Unknown S22 trace layout for " + key)
            fields[key] = matches[0]["st_value"], size


def trace_params(read, start, tag, expected=None):
    row = read("rt_next", "rt_samples", "pop_pending", "pop_error")
    count = (row["rt_next"] - start) & 0xffffffff
    require(count <= 64, f"{tag} trace overwritten ({count} events)")
    records = row["rt_samples"].to_bytes(1024, "little")
    window = [struct.unpack_from("<4I", records, ((start+k)%64)*16) for k in range(count)]
    params = [record for record in window if record[1] in (3, 4)]
    require(not row["pop_pending"] and not row["pop_error"], f"{tag} unfinished request")
    if expected is None:
        require(not params, f"{tag} unexpected command on preview/cancel {params}")
    else:
        field, target = expected
        wanted = [(3, field, target & 0xffffffff), (4, field, 1)]
        require([record[1:] for record in params] == wanted, f"{tag} wrong REQ/DONE {params}")
        # Diagnostic timestamps come from the guest. These deltas should
        # not be used to predict wall-clock latency on a physical camera.
        print(f"TRACE {tag} REQ/DONE {params}", flush=True)
    return row["rt_next"]


def exercise(key, snap, read, chosen, trace=False):
    """Dial choices are previews until SET. Assert the value and its inverse."""
    def idle(label):
        require(dashboard(snap(label)) in ("A", "C", "E"), f"{label} 未回到仪表")

    def press(*keys):
        for k in keys:
            key(k, 1.05 if k in ("q", "m", "spc") else 0.6)

    def verify(label, previous, field=None, expected=None):
        current = read(*WATCH)
        wanted = previous.copy()
        if field:
            wanted[field] = expected
        differences = {k: (v, current[k]) for k, v in wanted.items() if v != current[k]}
        require(not differences, f"{label} 属性不符（期望值、实测值）{differences}")
        return current

    def roundtrip(label, field, order, path, direct=False):
        if chosen and label not in chosen:
            return
        state = read(*WATCH)
        original = state[field]
        require(original in order, f"{label} 起始属性无法识别 {original}")
        pos = order.index(original)
        step = 1 if pos + 1 < len(order) else -1
        target = order[pos + step]
        for n, (direction, expected) in enumerate(((step, target), (-step, original)), start=1):
            tag = f"{label}-{n}"
            if trace:
                cursor = read("rt_next")["rt_next"]
            press(*path)
            snap(tag + "-open")
            press("bracket_right" if direction > 0 else "bracket_left")
            snap(tag + "-dial")
            verify(tag + " 拨轮预选", state)
            if trace:
                cursor = trace_params(read, cursor, tag)
            press("spc")
            snap(tag + "-set")
            state = verify(tag + " SET", state, field, expected)
            if trace:
                trace_params(read, cursor, tag, (FIELD_ID[label], expected))
            if not direct:
                press("q")
            idle(tag + "-home")
            verify(tag + " 返回仪表", state)
            if field == "studio_pop_wb_ph":
                print("  WB PH / LV", read(field, "wb_mode"), flush=True)
        print(f"PASS {label}  {field} {original} → {target} → {original}", flush=True)

    print("起始读数", read(*WATCH, "wb_mode", "lens_exists"), flush=True)
    require(read("shooting_mode")["shooting_mode"] == 3, "测试应从 M 档开始")
    idle("ready")
    roundtrip("iso", "raw_iso", [0, 72, 80, 88, 96, 104, 112, 120, 128], ["q"])
    thirds = [v for v in range(16, 153) if v % 8 in (0, 3, 5)]
    roundtrip("tv", "raw_shutter", thirds, ["q", "up"])
    roundtrip("wb", "studio_pop_wb_ph", [0, 1, 2, 8, 3, 4, 5, 6], ["up"], True)
    roundtrip("drive", "drive_mode", [0, 1, 16, 17, 7], ["left"], True)
    roundtrip("style", "raw_picstyle",
              [0x81, 0x82, 0x83, 0x86, 0x84, 0x85, 0x87, 0x21, 0x22, 0x23],
              ["down"], True)
    if not chosen or "ec" in chosen:
        key("9", 5.7)
        require(read("shooting_mode")["shooting_mode"] == 2, "模式盘未进入 Av 档")
        idle("av-mode")
        ec = [v for v in range(-40, 41) if abs(v) % 8 in (0, 3, 5)]
        roundtrip("ec", "ae", ec, ["q", "down", "left"])
    if not read("lens_exists")["lens_exists"]:
        print("SKIP 虚拟机无镜头，未验证光圈和原厂自动对焦。", flush=True)
    print("INFO 画质转交原厂，本测试不进行画质写入。", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="+", choices=("iso", "tv", "wb", "drive", "style", "ec"))
    parser.add_argument("--trace", action="store_true", help="Check the S22 event ring around each dial and SET")
    args = parser.parse_args()
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    version, release, fields = parameter_release()
    if args.trace:
        trace_fields(version, fields)
    root = run.PROJECT / "private/emulation"
    root.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix=version+"-writes-", dir=root))
    print(out, flush=True)
    with virtual_body(release) as folder:
        with observe(folder, out, fields) as (key, snap, read):
            exercise(key, snap, read, args.only, args.trace)


if __name__ == "__main__":
    main()
