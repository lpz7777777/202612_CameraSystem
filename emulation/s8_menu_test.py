#!/usr/bin/env python3
"""S8 on a temporary 700D card. Exercise the actual menu, restart and artwork fallback.

Run in WSL with python3 -B -u emulation/s8_menu_test.py. Use --only to
repeat one case. Neither the build tree nor a physical card is modified.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import tempfile

import run
from s4_check import crop
from s4_reboot import boot, read_preferences, virtual_body
from s5_check import check_markers
from s8_detect import dashboard
from studio_check import require, rgb

GOLD = bytes((213, 182, 0))
THEME = "studio.dash.theme"
ART = Path("ML/data/dials.dat")


def selected(image):
    # Studio row fill extends to x=12 and 704. Ignore icons and text.
    hits = [i for i in range(8)
            if all(rgb(image, x, 84 + 43*i) == GOLD for x in (20, 697))]
    return hits[0] if len(hits) == 1 else None


class Body:
    def __init__(self, key, snap):
        self.key, self.snap = key, snap

    def expect(self, name, expected):
        image = self.snap(name)
        actual = dashboard(image)
        require(actual == expected, f"{name} 应为 {expected}，实际为 {actual}")
        return image

    def quick(self, label, target):
        self.key("delete", 1.3)
        first = self.snap(label + "-open")
        if selected(first) is None:
            self.key("right", 0.85)  # First-start warning.
            first = self.snap(label + "-continue")
        row = selected(first)
        require(row in (0, 7), f"{label} 快捷首页")
        if row != target:
            self.key("up" if target == 7 else "down", 0.43)
            require(selected(self.snap(label + "-quick")) == target, f"{label} 快捷入口")

    def prefs(self, label, row=0):
        self.quick(label, 7)
        self.key("spc", 0.85)
        image = self.snap(label + "-prefs")
        require(selected(image) == 0, f"{label} 偏好设置应定位到语言")
        if row:
            for _ in range(row):
                self.key("down", 0.35)
            image = self.snap(label + "-row")
            require(selected(image) == row, f"{label} 偏好设置第 {row+1} 行")
        return image

    def close(self, label, expected):
        self.key("delete", 1.75)
        return self.expect(label, expected)

    def change_theme(self, label, expected):
        before = self.prefs(label, 5)
        self.key("spc", 0.52)
        self.snap(label + "-choices")
        self.key("bracket_right", 0.52)
        self.snap(label + "-dial")
        self.key("spc", 0.58)
        after = self.snap(label + "-selection")
        require(selected(after) == 5, f"{label} SET 应回到仪表主题")
        require(crop(before, 385, 280, 685, 317) != crop(after, 385, 280, 685, 317),
                f"{label} 拨轮更改主题名称")
        image = self.close(label, expected)
        print("PASS", label, expected, flush=True)
        return image

    def film(self, label, index):
        self.quick(label, 0)
        self.key("spc", 0.86)
        if index:
            self.key("bracket_right", 0.49)
        check_markers(self.snap(label + "-film"), GOLD, 0, index, 11)
        self.key("spc", 1.53)
        self.snap(label + "-applied")
        return self.close(label, "C")

    def toggle(self, label, expected):
        before = self.prefs(label, 4)
        self.key("spc", 0.62)
        after = self.snap(label + "-selection")
        require(selected(after) == 4 and
                crop(before, 435, 237, 685, 274) != crop(after, 435, 237, 685, 274),
                f"{label} 切换拍摄仪表开关")
        self.key("delete", 2.1)
        image = self.expect(label, expected)
        if expected is None:
            # The native stills page has a large white M at top left.
            mode = crop(image, 40, 42, 108, 104)
            require(run.visible(image) and selected(image) is None and
                    sum(px > 185 for px in mode[::3]) > 390, "应恢复佳能待机屏幕")
        return image


def check_menus(build, screens):
    with virtual_body(build) as folder:
        with boot(folder, screens, "1") as (key, snap, _):
            body = Body(key, snap)
            home = body.expect("01-A", "A")
            zh = body.prefs("02-en")
            key("spc", 0.73)
            en = snap("02-english-prefs")
            # Check the actual new row, not just other established labels.
            area = (40, 280, 685, 317)
            require(crop(zh, *area) != crop(en, *area), "仪表主题中英文")
            translated = body.close("02-English-A", "A")
            require(crop(home, 0, 410, 720, 480) != crop(translated, 0, 410, 720, 480),
                    "A 底栏应随语言切换")
            body.prefs("03-zh")
            key("spc", 0.73)
            require(crop(snap("03-chinese-prefs"), *area) == crop(zh, *area),
                    "恢复中文主题行")
            body.close("03-Chinese-A", "A")

            original = body.change_theme("04-C", "C")
            gold = body.film("05-C-Gold", 0)
            portra = body.film("06-C-Portra", 1)
            # Ignore labels. The canister itself must change with the active recipe.
            require(len({crop(im, 54, 84, 215, 267) for im in (original, gold, portra)}) == 3,
                    "C 原设置、Gold、Portra 需显示三种不同卷身")
        cfg = read_preferences(folder)
        require(cfg.get(THEME) == "2", "关机后应保存 C")
        print("PASS A 中英文、C 卷身联动，首次关机", cfg, flush=True)

        with boot(folder, screens, "2") as (key, snap, _):
            body = Body(key, snap)
            body.expect("07-restart-C", "C")
            body.change_theme("08-E", "E")
            body.toggle("09-Canon", None)
            body.toggle("10-resume-E", "E")
            body.change_theme("11-classic", "classic")
            body.change_theme("12-return-A", "A")
        cfg = read_preferences(folder)
        require(cfg.get(THEME, "1") == "1" and cfg.get("studio.dashboard", "1") == "1",
                "回到 A 时应保存默认主题和启用状态")
        print("PASS C 重启、E、佳能开关、经典、A；第二次关机", cfg, flush=True)


def check_art(build, screens, case):
    with tempfile.TemporaryDirectory(prefix="s8-panel-", dir=run.HOME) as tmp:
        payload = Path(tmp) / "payload"
        # Always omit the original from the disposable copy. For corruption
        # keep the right length to test checksum rejection, not just size.
        shutil.copytree(build, payload, ignore=shutil.ignore_patterns(ART.name))
        if case == "corrupt":
            data = bytearray((build / ART).read_bytes())
            data[len(data)//2] ^= 1
            (payload / ART).write_bytes(data)
        with virtual_body(payload) as folder:
            with boot(folder, screens, case) as (key, snap, _):
                body = Body(key, snap)
                body.expect("fallback", "classic")
                body.change_theme("fallback-C", "classic")
        print("PASS", case, "dials.dat，首次启动和切换主题均回退经典", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("menus", "missing", "corrupt"))
    opts = parser.parse_args()
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",
                      QEMU_AUDIO_DRV="none", SDL_AUDIODRIVER="dummy")
    build = run.BUILDS["s8"]
    run.check_file(build / ART)
    root = run.PROJECT / "private/emulation"
    root.mkdir(parents=True, exist_ok=True)
    screens = Path(tempfile.mkdtemp(prefix="s8-themes-", dir=root))
    print(screens, flush=True)
    for item in (Path("autoexec.bin"), ART):
        print(item, hashlib.sha256((build / item).read_bytes()).hexdigest(), flush=True)
    if opts.only in (None, "menus"):
        check_menus(build, screens)
    for case in ("missing", "corrupt"):
        if opts.only in (None, case):
            check_art(build, screens, case)


if __name__ == "__main__":
    main()
