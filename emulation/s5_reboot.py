"""Reboot and artwork-fallback checks for S5–S9 using fresh virtual cards."""
import argparse
import os
from pathlib import Path
import shutil
import tempfile

import run
from s4_check import applied_rows, selected_row
from s4_reboot import boot, read_preferences, virtual_body
from s5_check import header
from studio_check import require, rgb


def check_reboots(build, screens):
    with virtual_body(build) as folder:
        for n in (1, 2, 3):
            with boot(folder, screens, n) as (key, snap, accent):
                if n == 1:
                    key("delete", 1.4)
                    key("right", 1.1)
                    key("spc")
                    gallery = snap("gallery")
                    key("q")
                    listing = snap("list")
                    require(header(gallery) == header(listing), "首次切换视图时公共顶栏不应改变")
                    require(selected_row(listing, accent) == 0 and not applied_rows(listing, accent),
                            "首次切换列表不应选用配方")
                    key("delete", 2.3)
                elif n == 2:
                    # No intervening ML menu. Saving this preview must still work at shutdown.
                    key("l", 2.2)
                    key("spc-bracket_right", 1.5)
                    require(rgb(snap("gold"), 60, 55) == accent, "取景选片")
                    key("spc", 1.1)
                    key("l", 2.2)
                    snap("chosen")
                else:
                    # The simulated MPU resets independently of ML's saved preferences.
                    key("delete", 1.5)
                    snap("quick")
                    key("spc")
                    require(selected_row(snap("list"), accent) == 0, "重启后未保留列表视图")
                    key("bracket_left")
                    require(selected_row(snap("backup"), accent) == 5, "主拨轮反向切换至恢复原设置")
                    key("spc", 1.6)
                    snap("restored")
                    key("delete", 2.2)
            cfg = read_preferences(folder)
            print(f"第 {n} 次关机", cfg, flush=True)
            require(cfg.get("studio.rolls") == "0", "保存列表偏好")
            backup = int(cfg.get("studio.film.v1", "0"))
            verified = int(cfg.get("studio.film.s3", "0"))
            if n == 2:
                require(backup != 0 and verified == (backup | (1 << 16)),
                        "单独使用实时取景后应保存首款配方和原始参数")
            else:
                require(not backup and not verified, f"第 {n} 次关机后仍有配方记录")
    print("PASS 视图偏好、实时取景独立保存和恢复原设置", flush=True)


def check_missing_art(build, screens):
    # Build a fresh input in a temporary directory. Never rename the real payload.
    run.check_file(build / "ML" / "data" / "shelf.dat")
    with tempfile.TemporaryDirectory(prefix="s5-art-", dir=run.HOME) as tmp:
        payload = Path(tmp) / "no-shelf"
        shutil.copytree(build, payload, ignore=shutil.ignore_patterns("shelf.dat"))
        with virtual_body(payload) as folder:
            with boot(folder, screens, "missing") as (key, snap, accent):
                key("delete", 1.4)
                key("right", 1.1)
                key("spc")
                listing = snap("list")
                require(selected_row(listing, accent) == 0, "无图时应降级为列表")
                key("bracket_right")
                next_item = snap("next")
                require(selected_row(next_item, accent) == 1 and not applied_rows(next_item, accent),
                        "无图列表仍可用主拨轮浏览")
                key("left")
                quick = snap("quick")
                require(header(quick) != header(listing), "无图列表仍可切换栏目")
                key("right")
                back = snap("back")
                require(header(back) == header(listing) and selected_row(back, accent) == 1,
                        "无图列表切回后仍保留原选择")
                key("spc", 1.5)
                require(applied_rows(snap("applied"), accent) == [1], "无图列表仍可应用配方")
                key("delete", 2.2)
    print("PASS 缺少 shelf.dat 时自动降级，列表选择与应用仍有效", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--missing-art", action="store_true",
                        help="另外用缺少 shelf.dat 的临时镜像检查列表回退")
    parser.add_argument("--build", choices=run.studio_since("s5"), default="s5")
    options = parser.parse_args()
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    root = run.PROJECT / "private" / "emulation"
    root.mkdir(parents=True, exist_ok=True)
    screens = Path(tempfile.mkdtemp(prefix=options.build+"-reboot-", dir=root))
    print(screens, flush=True)
    build = run.BUILDS[options.build]
    check_reboots(build, screens)
    if options.missing_art:
        check_missing_art(build, screens)


if __name__ == "__main__":
    main()
