#!/usr/bin/env python3
"""Exercise S9's Quick theme picker on a disposable 700D virtual card.

WSL: python3 -B -u emulation/s9_menu_test.py --only quick
Omit --only to additionally replay the S8 preference and fallback checks.
"""
import argparse
import os
from pathlib import Path
import tempfile

import run
from s4_check import crop
from s4_reboot import boot, read_preferences, virtual_body
from s5_check import tab_identity
from s8_menu_test import ART, GOLD, THEME, Body, check_art, check_menus, selected
from studio_check import check_tools, require, rgb


def value(image, row):
    """Compare the right-aligned value in two selected Studio rows."""
    y = 63 + row * 43
    return crop(image, 425, y + 4, 682, y + 38)


def check_picker(image, theme):
    # Sample both ends of each choice, outside all localized text.
    hits = [i for i in range(4)
            if all(rgb(image, x + i * 153, 10) == GOLD for x in (20, 158))]
    require(hits == [("classic", "A", "C", "E").index(theme)],
            f"仪表预览应仅高亮 {theme}，实际序号 {hits}")


class QuickBody(Body):
    def quick(self, label, target):
        self.key("delete", 1.3)
        page = self.snap(label + "-open")
        if selected(page) is None:
            self.key("right", 0.85)  # First-start warning.
            page = self.snap(label + "-continue")
        row = selected(page)
        require(row in (0, 6, 7), f"{label} 快捷页起始行 {row}")
        delta = (target - row) % 8
        for _ in range(min(delta, 8 - delta)):
            self.key("down" if delta <= 4 else "up", 0.43)
        page = self.snap(label + "-quick")
        require(selected(page) == target, f"{label} 快捷页第 {target+1} 行")
        return page

    def edit(self, label, previous, control, expected):
        before = self.quick(label, 6)
        self.key("spc", 0.95)
        opened = self.snap(label + "-picker")
        check_picker(opened, previous)
        self.key(control, 0.65)
        preview = self.snap(label + "-dial")
        check_picker(preview, expected)
        require(crop(opened, 0, 65, 720, 403) != crop(preview, 0, 65, 720, 403),
                f"{label} 主题预览画面未更新")
        self.key("spc", 0.65)
        after = self.snap(label + "-confirmed")
        require(selected(after) == 6 and
                tab_identity(before, GOLD) == tab_identity(after, GOLD),
                f"{label} SET 应返回快捷页第 7 行")
        require(value(before, 6) != value(after, 6), f"{label} 快捷页主题名未更新")
        return after


def check_quick(build, screens):
    with virtual_body(build) as folder:
        with boot(folder, screens, "1") as (key, snap, _):
            body = QuickBody(key, snap)
            body.expect("01-start", "A")
            quick_c = body.edit("02-C", "A", "bracket_right", "C")
            body.close("03-applied", "C")
            prefs_c = body.prefs("04-prefs-C", 5)
            require(value(prefs_c, 5) == value(quick_c, 6),
                    "快捷页确认后，偏好设置应显示相同的仪表主题")
            body.close("05-before-restart", "C")
        require(read_preferences(folder).get(THEME) == "2", "快捷页选择 C 后应保存设置")
        print("PASS 快捷页 A → C、原位确认、偏好同步与关机保存", flush=True)

        with boot(folder, screens, "2") as (key, snap, _):
            body = QuickBody(key, snap)
            body.expect("06-restart", "C")
            body.change_theme("07-prefs-E", "E")
            # The Quick picker must adopt E from Prefs before the reverse step.
            back = body.edit("08-back-C", "E", "bracket_left", "C")
            require(value(back, 6) == value(quick_c, 6), "反向拨轮未回到 C")
            check_tools(key, snap, s9=True)
            body.close("15-after-tools", "C")
        require(read_preferences(folder).get(THEME) == "2", "工具页不应改动主题")
        print("PASS 重启 C、偏好 E、快捷反向拨轮、工具栏减光镜计算", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("quick", "menus", "missing", "corrupt"))
    options = parser.parse_args()
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",
                      QEMU_AUDIO_DRV="none", SDL_AUDIODRIVER="dummy")
    build = run.BUILDS["s9"]
    run.check_file(build / ART)
    root = run.PROJECT / "private/emulation"
    root.mkdir(parents=True, exist_ok=True)
    screens = Path(tempfile.mkdtemp(prefix="s9-themes-", dir=root))
    print(screens, flush=True)
    if options.only in (None, "quick"):
        check_quick(build, screens)
    if options.only in (None, "menus"):
        check_menus(build, screens)
    for case in ("missing", "corrupt"):
        if options.only in (None, case):
            check_art(build, screens, case)


if __name__ == "__main__":
    main()
