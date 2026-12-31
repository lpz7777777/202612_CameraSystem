"""Use temporary QEMU disk images to check S4 settings and missing-art fallback."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import run
from s4_check import applied_rows, selected_row
from studio_check import require, rgb
from s8_detect import home_accent


@contextmanager
def virtual_body(build):
    with tempfile.TemporaryDirectory(prefix="s4-body-", dir=run.HOME) as tmp:
        folder = Path(tmp)
        (folder / "700D").mkdir()
        for name in ("ROM1.BIN", "SFDATA.BIN"):
            shutil.copyfile(run.ROM / name, folder / "700D" / name)
        os.environ["QEMU_EOS_WORKDIR"] = tmp
        run.make_card(folder, build)
        yield folder


@contextmanager
def boot(folder, screens, label):
    # Only this process's disposable sd.img persists across the three starts.
    args = [run.STUDIO_QEMU, "-M", "700D,firmware=boot=1",
            "-drive", "if=sd,file=sd.img,format=raw",
            "-drive", "if=ide,file=cf.img,format=raw,snapshot=on",
            "-serial", "null", "-nic", "none", "-monitor", "stdio", "-display", "none"]
    with tempfile.TemporaryFile() as log, subprocess.Popen(
            args, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log
    ) as proc:
        def key(k, delay=0.8):
            run.press(proc, k, delay)

        def snap(name):
            image = run.frame(proc, folder)
            run.save_png(image, screens / f"{label}-{name}.png")
            return image

        try:
            run.start_camera(proc, folder, log, False)
            time.sleep(2.2)
            accent = home_accent(snap("start"))
            require(accent[0] > 150 and accent[1] > 135 and accent[2] < 85, "待机仪表")
            yield key, snap, accent
            key("f10", 0.4)
            require(proc.wait(timeout=12) == 0, "模拟器关机")
        finally:
            if proc.poll() is None:
                proc.kill()


def read_preferences(folder):
    sd = folder / "sd.img"
    with sd.open("rb") as f:
        offset = int.from_bytes(f.read(512)[454:458], "little") * 512
    raw = subprocess.check_output([run.MCOPY.parent / "mtype", "-i", f"{sd}@@{offset}",
                                   "::ML/SETTINGS/MAGIC.CFG"])
    return {k.strip(): v.strip() for k, _, v in (s.partition("=") for s in raw.decode().splitlines())
            if k.strip().startswith("studio.")}


def check_reboots(build, screens):
    with virtual_body(build) as folder:
        for n in (1, 2, 3):
            with boot(folder, screens, n) as (key, snap, accent):
                if n == 1:
                    key("delete", 1.4)
                    key("right", 1.1)
                    key("spc")
                    snap("gallery")
                    key("q")
                    listing = snap("list")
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
                    key("up")
                    require(selected_row(snap("backup"), accent) == 5, "列表末项恢复原设置")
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
    print("PASS S4 视图偏好、实时取景独立保存和恢复原设置", flush=True)


def check_missing_art(build, screens):
    # Build a fresh input in a temporary directory. Never rename the real payload.
    run.check_file(build / "ML" / "data" / "shelf.dat")
    with tempfile.TemporaryDirectory(prefix="s4-art-", dir=run.HOME) as tmp:
        payload = Path(tmp) / "no-shelf"
        shutil.copytree(build, payload, ignore=shutil.ignore_patterns("shelf.dat"))
        with virtual_body(payload) as folder:
            with boot(folder, screens, "missing") as (key, snap, accent):
                key("delete", 1.4)
                key("right", 1.1)
                key("spc")
                listing = snap("list")
                require(selected_row(listing, accent) == 0, "无图时应降级为列表")
                key("down")
                next_item = snap("next")
                require(selected_row(next_item, accent) == 1 and not applied_rows(next_item, accent),
                        "无图列表仍可浏览")
                key("spc", 1.5)
                require(applied_rows(snap("applied"), accent) == [1], "无图列表仍可应用配方")
                key("delete", 2.2)
    print("PASS S4 缺少 shelf.dat 时自动降级，列表选择与应用仍有效", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--missing-art", action="store_true",
                        help="另外用缺少 shelf.dat 的临时镜像检查列表回退")
    options = parser.parse_args()
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    root = run.PROJECT / "private" / "emulation"
    root.mkdir(parents=True, exist_ok=True)
    screens = Path(tempfile.mkdtemp(prefix="s4-reboot-", dir=root))
    print(screens, flush=True)
    build = run.BUILDS["s4"]
    check_reboots(build, screens)
    if options.missing_art:
        check_missing_art(build, screens)


if __name__ == "__main__":
    main()
