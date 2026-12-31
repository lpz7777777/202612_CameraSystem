#!/usr/bin/env python3
"""Sample real 700D QEMU frames around Quick → Film and the reverse.

WSL: python3 -B emulation/film_transition.py --build s6
     python3 -B emulation/film_transition.py --build s6 --first set
     python3 -B emulation/film_transition.py --build s8 --av --saved --repeat 2

Uses run.py's disposable SD and unmodified production package. Screenshots
and timings go to private/emulation/. A sample is a complete QEMU PPM, not
necessarily a new LCD refresh. Times are monotonic host times after sendkey.
Each changed image receives a PNG, each request a CSV timestamp and the
entire run a report.json. Exit status 1 includes visible black / native
frames and discontinuities beyond a single in-progress scanline boundary.
"""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

sys.dont_write_bytecode = True
import run
from s4_check import applied_rows, crop, selected_row
from s5_check import active_tab, center, check_markers, tab_identity
from studio_check import require, rgb
from s8_detect import home_accent

GOLD = bytes((213, 182, 0))


def quick(image):
    return (rgb(image, 20, 75) == rgb(image, 687, 75) == GOLD and
            GOLD in image[2160 * 50 + 3 * 195:2160 * 50 + 3 * 233])


def screen(image):
    # Ignore the bottom corner's emulated card LED. The native stills
    # screen has a large white M and a white battery outline on the left.
    body = image[:2160 * 460:21]
    if max(body) < 32:
        return "black"
    if max(body) - min(body) < 8:
        return "blank"
    # The local Canon firmware opens its yellow setup menu. Check the
    # divider, as well as the solid left edge of any highlighted row.
    # The latter survives even with a partially replaced header.
    amber = bytes((174, 134, 0))
    if (all(rgb(image, x, 84) == amber for x in (14, 417, 518, 649)) or
            any(all(rgb(image, x, y) == amber for x in (9, 13, 23, 32))
                for y in range(104, 452, 13))):
        return "canon-menu"
    if (all(min(rgb(image, x, y)) > 165 for x in (48, 102) for y in (47, 72, 97))
            and all(min(rgb(image, x, 411)) > 165 for x in (52, 84, 115))):
        return "canon"
    if quick(image):
        return "quick"
    if home_accent(image) == GOLD:
        return "dashboard"
    if rgb(image, 65, 89) == GOLD and rgb(image, 687, 75) != GOLD:
        return "gallery"
    if any(rgb(image, 7, 89 + 58 * i) == GOLD for i in range(6)):
        return "list"
    if GOLD in image[2160 * 50 + 3 * 185:2160 * 51]:
        return "ml-tab"
    return "unknown"


def record(proc, work, key, seconds, interval):
    # Retain only changed RGB arrays. Defer all PNG, hash and analysis work
    # until after the burst so compression and Windows I/O cannot hide a flash.
    first = run.frame(proc, work, interval)
    pictures, samples = [first], []
    start = time.monotonic()
    run.send(proc, f"sendkey {key} 100")
    while True:
        before = time.monotonic()
        image = run.frame(proc, work, interval)
        after = time.monotonic()
        if image != pictures[-1]:
            pictures.append(image)
        samples.append((1000 * (before - start), 1000 * (after - start), len(pictures) - 1))
        if after - start >= seconds:
            return pictures, samples


def scan_role(body, origin, target):
    if body == origin:
        return "source"
    if body == target:
        return "target"
    # QEMU can sample the middle of a buffer copy. Accept a single moving
    # boundary, with destination scanlines above and source below. A third
    # image, even a partial page, always fails if it spans multiple rows.
    split = False
    for i in range(0, len(body), 2160):
        row = body[i:i+2160]
        if not split and row == target[i:i+2160]:
            continue
        if split and row != origin[i:i+2160]:
            return "other"
        split = True
    return "scan"


def measure(folder, label, key, pictures, samples):
    # Compare the actual body of the menu. The number of tabs can change on
    # opening, and the footer contains context help and status messages.
    body = slice(2160 * 55, 2160 * 414)
    origin, target = pictures[0][body], pictures[-1][body]
    states, reached, errors = [], False, []
    for index, picture in enumerate(pictures):
        page = screen(picture)
        role = scan_role(picture[body], origin, target)
        filename = f"{label}-{index:03d}-{page}.png"
        run.save_png(picture, folder / filename)
        # During SET on a recipe, ML may legitimately update the applied
        # indicator before the confirmation message. A blank never qualifies.
        if (page in ("black", "blank", "canon", "canon-menu", "dashboard") or
                (page == "unknown" and role != "scan") or
                (label != "apply-portra" and (role == "other" or (reached and role == "source")))):
            errors.append(filename)
        reached |= role == "target"
        times = [b for a, b, i in samples if i == index]
        states.append(dict(page=page, role=role, png=filename, samples=len(times),
                           first_ms=round(times[0], 2) if times else None,
                           last_ms=round(times[-1], 2) if times else None,
                           sha256=hashlib.sha256(picture).hexdigest()))
    with (folder / (label + ".csv")).open("w", newline="") as out:
        rows = csv.writer(out)
        rows.writerow(("request_ms", "received_ms", "page", "role", "png"))
        for before, after, i in samples:
            state = states[i]
            rows.writerow((round(before, 3), round(after, 3), state["page"], state["role"], state["png"]))
    gaps = [b - a for a, b, i in samples]
    summary = dict(label=label, key=key, samples=len(samples), duration_ms=round(samples[-1][1], 2),
                   median_ms=round(statistics.median(gaps), 2), max_ms=round(max(gaps), 2),
                   target_ms=next((round(b, 2) for a, b, i in samples if states[i]["role"] == "target"), None),
                   frames=states, unexpected=errors)
    print(f"{label:23} {len(samples):4d} samples, {summary['median_ms']:5.2f} ms  " +
          " → ".join("scan" if s["role"] == "scan" else s["page"] for s in states) +
          ("  ! " + ", ".join(errors) if errors else ""), flush=True)
    return summary


def test(proc, work, build, options):
    root = run.PROJECT / "private/emulation"
    root.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix=f"{build}-film-", dir=root))
    print(output, flush=True)
    report = dict(build=build, first=options.first, repeats=options.repeat,
                  saved=options.saved, mode="Av" if options.av else "M",
                  interval_ms=options.interval_ms, autoexec_sha256=hashlib.sha256(
        (run.BUILDS[build] / "autoexec.bin").read_bytes()).hexdigest(), steps=[], passed=False)

    def save():
        (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")

    def step(label, key, seconds=0.65):
        pictures, samples = record(proc, work, key, seconds, options.interval_ms / 1000)
        report["steps"].append(measure(output, label, key, pictures, samples))
        save()
        return pictures[-1]

    def gallery(image, index):
        check_markers(image, GOLD, 0, index, 11)
        require(tab_identity(image, GOLD) == film_tab, "胶片栏目")
        return center(image)

    def listing(image, index, applied=False):
        require(tab_identity(image, GOLD) == film_tab, "胶片列表栏目")
        require(selected_row(image, GOLD) == index, "胶片列表选中行")
        require(applied_rows(image, GOLD) == ([index] if applied else []), "配方确认标记")
        return crop(image, 200, 65 + 58 * index, 690, 110 + 58 * index)

    time.sleep(2)
    if options.av:
        run.press(proc, "9", 5.7)
    dashboard = run.frame(proc, work)
    require(screen(dashboard) == "dashboard", "初始仪表")
    run.save_png(dashboard, output / "00-dashboard.png")
    run.press(proc, "delete", 1.3)
    if not quick(run.frame(proc, work)):
        run.press(proc, "right", 1.1)  # ML first-start warning
    start = run.frame(proc, work)
    run.save_png(start, output / "00-quick.png")
    require(quick(start), "初始快捷页")
    # Exercise both entries on fresh menu openings. Within-menu returns
    # are measured separately below, as the native dialog may stay open.
    entrances = [("right", "right"), ("set", "spc")]
    if options.first == "set":
        entrances.reverse()
    first = step("01-" + entrances[0][0], entrances[0][1])
    film_tab = tab_identity(first, GOLD)
    require(24 <= active_tab(first, GOLD) - active_tab(start, GOLD) <= 43, "从快捷页进入相邻胶片栏")
    gold = gallery(first, 0)
    require(quick(step("02-left", "left")), "返回快捷页")
    run.press(proc, "delete", 1.5)
    dashboard = run.frame(proc, work)
    run.save_png(dashboard, output / "02-closed.png")
    require(screen(dashboard) == "dashboard", "重新打开前应回到待机仪表")
    run.press(proc, "delete", 1.5)
    require(quick(run.frame(proc, work)), "重新打开快捷页")
    second = step("03-" + entrances[1][0], entrances[1][1])
    require(gallery(second, 0) == gold, "SET 与右键入口")
    portra = gallery(step("04-dial-portra", "bracket_right"), 1)
    require(portra != gold, "Portra 的卷芯应与 Gold 不同")
    for view in ("gallery", "list"):
        if view == "list":
            portrait_row = listing(step("05-q-list", "q"), 1)
            listing(step("06-dial-gold", "bracket_left"), 0)
            require(listing(step("07-dial-portra", "bracket_right"), 1) == portrait_row, "列表拨轮选 Portra")
        for n in range(options.repeat):
            for key, reverse, direction in (("left", "right", -1), ("right", "left", 1)):
                label = f"{view}-{n+1}-{key}"
                adjacent = step(label, key)
                # The icons repack slightly as ML discovers additional
                # tabs. Check direction and the adjacent page's identity.
                dx = direction * (active_tab(adjacent, GOLD) - active_tab(first, GOLD))
                require(24 <= dx <= 49 and quick(adjacent) == (direction < 0), "左右相邻栏目")
                back = step(label + "-back", reverse)
                if view == "gallery":
                    require(gallery(back, 1) == portra, "往返后保留 Portra 胶卷")
                else:
                    require(listing(back, 1) == portrait_row, "往返后保留 Portra 列表行")
    require(gallery(step("08-q-roll", "q"), 1) == portra, "Q 返回 Portra 胶卷")
    step("apply-portra", "spc", 1.3)
    listing(step("09-confirm-list", "q"), 1, applied=True)
    count = sum(s["samples"] for s in report["steps"])
    bad = sum(len(s["unexpected"]) for s in report["steps"])
    report.update(samples=count, unexpected=bad, passed=not bad)
    save()
    print(f"左右往返、胶卷和列表拨轮、Portra 机身回读通过。采样 {count} 帧，异常变帧 {bad}。")
    return int(bool(bad))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", choices=run.studio_since("s6"), default="s6")
    parser.add_argument("--av", action="store_true", help="从 Av 档仪表进入菜单")
    parser.add_argument("--saved", action="store_true", help="在临时卡上使用本机留存的设置快照")
    parser.add_argument("--first", choices=("right", "set"), default="right", help="冷启动后的首个入口")
    parser.add_argument("--repeat", type=int, default=1, help="每种视图的左右往返次数")
    parser.add_argument("--interval-ms", type=float, default=0.5, help="读取 PPM 的轮询间隔，单位毫秒")
    options = parser.parse_args()
    if options.build not in run.BUILDS or options.repeat < 1 or not 0.1 <= options.interval_ms <= 20:
        parser.error("请检查 run.py 版本、重复次数和轮询间隔 (0.1–20ms)")
    with tempfile.TemporaryDirectory(dir=run.HOME) as tmp:
        package = run.BUILDS[options.build]
        if options.saved:
            package = Path(shutil.copytree(package, Path(tmp) / "payload"))
            shutil.copytree(run.PROJECT / "private/settings" / options.build,
                            package / "ML/SETTINGS", dirs_exist_ok=True)
        with patch.dict(run.BUILDS, {options.build: package}), \
                patch.object(sys, "argv", ["run.py", "--test", "--build", options.build]), \
                patch.dict(os.environ, {"EOS_LOCAL_LOG": "0"}), \
                patch.object(run, "capture", lambda proc, work, build: test(proc, work, build, options)):
            return run.main()


if __name__ == "__main__":
    sys.exit(main())
