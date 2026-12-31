"""700D S6–S9 checks on a disposable SD. Only read the optional *local* settings snapshot."""
from pathlib import Path
import argparse
import os
import shutil
import sys
import tempfile
import time
from unittest.mock import patch

import run
from studio_check import require, rgb
from s8_detect import home_accent, dashboard


def capture(proc, work, build):
    root = run.PROJECT / "private/emulation"
    root.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix=build+"-av-", dir=root))
    print(out, flush=True)
    def snap(name):
        pic = run.frame(proc, work)
        run.save_png(pic, out / (name + ".png"))
        return pic

    def key(k, delay=0.8):
        run.press(proc, k, delay)

    time.sleep(2.2)
    accent = home_accent(snap("home"))
    require(accent == bytes((213, 182, 0)), "待机仪表")
    key("9", 5.7)
    home = snap("av")
    require(home_accent(home) == accent, "Av 仪表")
    key("delete", 1.3)
    if rgb(snap("first"), 20, 75) != accent:
        key("right", 1.1)
    quick = snap("quick")
    require(rgb(quick, 20, 75) == accent, "快捷页")
    # Only the dashboard and the direct landing page should be visible.
    # Read both markers near the top edge to allow a normal LCD scanout.
    marker = {"classic": (27,33), "A": (25,53), "C": (25,52), "E": (25,49)}[dashboard(home)]
    count = 0
    for turn in range(7):
        run.send(proc, "sendkey delete 90")
        end = time.monotonic() + 0.64
        while time.monotonic() < end:
            image = run.frame(proc, work, 0.007)
            count += 1
            at_home = (rgb(image,*marker)==rgb(home,*marker)
                       if build in run.studio_since("s8") else rgb(image,27,33)==accent)
            if not at_home and rgb(image, 20, 75) != accent:
                run.save_png(image, out / f"unexpected-{count}.png")
                raise RuntimeError("中途出现其他页面")
        require(home_accent(image) == accent if turn % 2 == 0 else rgb(image, 20, 75) == accent,
                f"第 {turn+1} 次切换")
    print(f"PASS Av 仪表与快捷页往返，抽查 {count} 帧。", flush=True)

    def hud(name):
        image = snap(name)
        require(rgb(image, 60, 55) == accent, "未显示选片条 " + name)
        # The 700D model supplies flat grey at 1x. Index 0x03 actually
        # renders black here. Index 0x00 must leave the feed visible.
        require(rgb(image, 360, 240) == rgb(live, 360, 240) != bytes(3), "取景被覆盖")
        return image[52*2160:94*2160]

    key("l", 2.2)
    live = snap("lv")
    key("spc", 0.9)
    require(rgb(snap("tap"), 60, 55) != accent, "短按 SET")
    run.send(proc, "sendkey spc 900")
    time.sleep(1.6)
    armed = hud("armed")
    key("bracket_right", 1.35)
    gold = hud("gold")
    require(gold != armed, "拨轮首格")
    key("down", 1.35)
    require(hud("portra") != gold, "下键换卷")
    key("up", 1.35)
    require(hud("up") == gold, "上键返回")
    key("m", 1.6)
    require(rgb(snap("cancel"), 60, 55) != accent, "MENU 取消")
    key("bracket_left", 0.8)
    require(rgb(snap("released"), 60, 55) != accent, "释放拨轮")
    for view in ("roll", "list"):
        key("delete", 1.3)
        require(rgb(snap(view+"-quick"), 20, 75) == accent, "取景快捷")
        key("spc", 0.95)
        if view == "list":
            key("q")
        snap(view)
        key("p", 1.5)
        require(hud(view+"-play") == gold, "回放键预览 " + view)
        if view == "roll":
            key("m", 1.6)
        else:
            key("bracket_left", 1.45)
            require(hud("tri-x") != gold, "反向拨轮")
            key("spc", 1.3)
    require(rgb(snap("kept"), 60, 55) != accent, "SET 确认")
    key("l", 2.4)
    chosen = snap("av-confirmed")
    require(home_accent(chosen) == accent and (chosen[60*2160:380*2160] != home[60*2160:380*2160] if dashboard(home)=="C" else chosen[435*2160:] != home[435*2160:]),
            "退出后仪表显示配方")
    print("PASS Av 短按、长按、拨轮、上下、取消、展架和列表 PLAY、确认、返回仪表。")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saved", action="store_true", help="仅复制本机留存的更新前设置快照到虚拟卡")
    parser.add_argument("--build", choices=run.studio_since("s6"), default="s6")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=run.HOME) as tmp:
        src = run.BUILDS[args.build]
        if args.saved:
            dest = Path(tmp) / "payload"
            shutil.copytree(src, dest)
            shutil.copytree(run.PROJECT / "private/settings" / args.build, dest / "ML/SETTINGS", dirs_exist_ok=True)
            src = dest
        with patch.dict(run.BUILDS, {args.build: src}), patch.object(run, "capture", capture), \
             patch.object(sys, "argv", ["run.py", "--build", args.build, "--test"]):
            return run.main()


if __name__ == "__main__":
    sys.exit(main())
