#!/usr/bin/env python3
"""Run a local EOS 700D with private flash files and a disposable virtual card."""
import argparse
import binascii
import lzma
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

PROJECT = Path(__file__).resolve().parents[1]
HOME = Path.home() / "ml700d-qemu"
QEMU = HOME / "build/arm-softmmu/qemu-system-arm"
STUDIO_QEMU = HOME / "build-studio/arm-softmmu/qemu-system-arm"
IMG = HOME / "build/qemu-img"
MCOPY = HOME / "local/usr/bin/mcopy"
TEMPLATE = HOME / "qemu/magiclantern/disk_images/sd.qcow2.xz"
ROM = PROJECT / "private/rom"
# All currently supported Studio releases, in feature order. S15a inherits
# S15's tooling; later releases include S15a. Keep the history explicit,
# independent of build output directories present on the host.
STUDIO_RELEASES = ("studio", *(f"s{i}" for i in range(3, 16)), "s15a",
                   *(f"s{i}" for i in range(16, 30)), "s29a", "s29b", "s30", "s30a", "s30b", "s31", "s32", "s33", "s34", "s35", "s35a", "s36", "s36a", "s37", "s37a", "s38", "s38a", "s39")


def studio_since(first):
    """Release choices for tests that require features introduced in first."""
    return STUDIO_RELEASES[STUDIO_RELEASES.index(first):]


BUILDS = {
    **{key: PROJECT / ("build/700D.115-" + key) for key in reversed(STUDIO_RELEASES)},
    "zh": PROJECT / "build/700D.115-zh",
    "original": PROJECT / "vendor/ml-original",
    "debug": PROJECT / "private/qemu-only",
}


def check_file(path, size=None):
    if not path.is_file() or (size is not None and path.stat().st_size != size):
        raise RuntimeError(f"缺少文件或尺寸不符  {path}")


def make_card(folder, build):
    # Upstream's virtual SD is already a FAT16 boot disk. No physical drives.
    archive = folder / "template.qcow2"
    archive.write_bytes(lzma.decompress(TEMPLATE.read_bytes()))
    sd = folder / "sd.img"
    subprocess.run([IMG, "convert", "-f", "qcow2", "-O", "raw", archive, sd], check=True)
    with sd.open("rb") as f:
        mbr = f.read(512)
        start = int.from_bytes(mbr[454:458], "little") * 512
        f.seek(start)
        vbr = f.read(512)
    if mbr[510:512] != b"\x55\xaa" or vbr[64:72] != b"BOOTDISK":
        raise RuntimeError("QEMU 模板卡格式异常")
    subprocess.run([MCOPY, "-i", f"{sd}@@{start}", "-so", build / "autoexec.bin",
                    build / "ML", "::"], check=True, stdin=subprocess.DEVNULL)
    # Match the post-installation SD. Otherwise the 2025 release tries to
    # back up ROM0 at startup, which the 700D QEMU model does not map.
    logs = folder / "LOGS"
    logs.mkdir()
    for name in ("ROM0.BIN", "ROM1.BIN"):
        check_file(ROM / name, 16 * 1024**2)
        shutil.copyfile(ROM / name, logs / name)
    subprocess.run([MCOPY, "-i", f"{sd}@@{start}", "-so", logs, "::ML/"],
                   check=True, stdin=subprocess.DEVNULL)
    # EOS models require a CF device too. Use a distinct image.
    subprocess.run([IMG, "convert", "-f", "qcow2", "-O", "raw", archive,
                    folder / "cf.img"], check=True)


def save_png(frame, out):
    def chunk(name, data):
        return (struct.pack(">I", len(data)) + name + data +
                struct.pack(">I", binascii.crc32(name + data)))
    rows = b"".join(b"\0" + frame[i:i+2160] for i in range(0, len(frame), 2160))
    out.write_bytes(b"\x89PNG\r\n\x1a\n" +
                    chunk(b"IHDR", struct.pack(">IIBBBBB", 720, 480, 8, 2, 0, 0, 0)) +
                    chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def send(process, command):
    process.stdin.write((command + "\n").encode("ascii"))
    process.stdin.flush()


def frame(process, folder, interval=0.05):
    out = folder / "screen.ppm"
    out.unlink(missing_ok=True)
    send(process, "screendump screen.ppm")
    raw = []
    for _ in range(round(3/interval)):
        if process.poll() is not None:
            raise RuntimeError(f"模拟器意外退出 {process.returncode}")
        time.sleep(interval)
        if out.exists():
            raw = out.read_bytes().split(b"\n", 3)
            if raw[:3] == [b"P6", b"720 480", b"255"] and len(raw[3]) == 720*480*3:
                return raw[3]
    raise RuntimeError(f"等待 720 × 480 仿真画面超时，帧头 {raw[:3]}")


def visible(image):
    # Reject the plain grey startup framebuffer and the red card LED.
    pixels = image[2160*20:2160*450:21]
    return sum(v > 185 for v in pixels) > 35 and sum(v < 65 for v in pixels) > 100


def press(process, key, delay=0.65):
    send(process, f"sendkey {key} 100")
    time.sleep(delay)


def start_camera(process, folder, log, probe):
    end = time.monotonic() + (5 if probe else 25)
    while time.monotonic() < end and process.poll() is None:
        time.sleep(0.35)
        if probe:
            data = os.pread(log.fileno(), 1024*1024, 0)
            if b"Now jump to AUTOEXEC.BIN" in data and b"RscMgr.c" in data:
                print("已进入 AUTOEXEC.BIN。空白串行闪存导致 RscMgr 断言，未进入菜单。")
                return 2
        elif visible(frame(process, folder)):
            break
    else:
        raise RuntimeError("未检测到有效界面。请核对同一台 700D 的 ROM1.BIN 和 SFDATA.BIN。")
    # The 700D model starts in video mode without a lens. Toggle through
    # LiveView into the still photo screen before sending menu keys.
    time.sleep(1.5)
    for attempt in range(5):
        current = frame(process, folder)
        # A white M on a black background distinguishes stills from the
        # lens warning and the grey LiveView screen. Wait for it explicitly.
        corner = b"".join(current[y*2160+120:y*2160+324:3] for y in range(42, 104))
        # A module safety warning can put white text over the simulated
        # lens prompt. Check a point outside that notification as well.
        i = 2160 * 33 + 27 * 3
        marker = current[i:i+3]
        from s8_detect import dashboard
        if dashboard(current) or (marker in (b"\x00\x00\x00", b"\xd5\xb6\x00") and
                corner.count(0) > 800 and sum(p > 185 for p in corner) > 390):
            time.sleep(0.45)
            return 0
        if attempt < 4:
            press(process, "v", 1.4)
    raise RuntimeError("未能切换到拍照 M 档，请重新启动仿真。")


def capture(process, folder, build):
    root = PROJECT / "private" / "emulation"
    if build in studio_since("s29a"):
        root = root / "runs" / build
    root.mkdir(parents=True, exist_ok=True)
    dest = Path(tempfile.mkdtemp(prefix="700D-", dir=root))
    print(f"截图已保存到  {dest}")

    def snap(name):
        image = frame(process, folder)
        save_png(image, dest / (name + ".png"))
        if not visible(image):
            raise RuntimeError("未检测到有效画面  " + name)
        return image

    if build in studio_since("s5"):
        from s5_check import test_s5
        return test_s5(lambda key,delay=0.60: press(process,key,delay),snap,s9=build in studio_since("s9"))
    if build == "s4":
        from s4_check import test_s4
        return test_s4(lambda key,delay=0.60: press(process,key,delay),snap)
    if build == "s3":
        from s3_check import test_s3
        return test_s3(lambda key,delay=0.60: press(process,key,delay),snap)
    if build == "studio":
        from studio_check import test_studio
        return test_studio(lambda key,delay=0.60: press(process,key,delay),snap)
    boot = snap("01-start")
    press(process, "delete", 1.4)
    warning = snap("02-warning")
    press(process, "right", 1.1)
    help_screen = snap("03-help")
    for _ in range(3):
        press(process, "left")
    prefs = snap("04-prefs")
    if boot == warning or warning == help_screen or help_screen == prefs:
        raise RuntimeError("未确认菜单响应。请检查截图中的启动提示或错误。")
    if build != "original":
        press(process, "spc", 1)
        english = snap("05-english")
        press(process, "spc", 1)
        chinese = snap("06-chinese")
        # Compare the menu rows only, independent of the status line and LED.
        rows = slice(2160*50, 2160*385)
        a, b, c = (image[rows] for image in (prefs, english, chinese))
        if sum(p != q for p, q in zip(a, b)) < 15000 or a != c:
            raise RuntimeError("切换语言前后的菜单不匹配。请检查截图。")
        press(process, "down")
        press(process, "q")
        snap("07-config")
        print("两次 SET 后，菜单已恢复到初始画面。")
    print("已完成启动和按键测试。文字与布局请结合截图确认。")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", choices=BUILDS, default="zh")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--test", action="store_true", help="本地无窗口按键和截图测试")
    mode.add_argument("--gallery", action="store_true", help="使用 S4 及后续版本的临时虚拟卡打开胶片模拟")
    mode.add_argument("--probe", action="store_true", help="仅以空白串行闪存检查早期启动")
    opt = parser.parse_args()
    if opt.gallery and opt.build not in studio_since("s4"):
        parser.error("--gallery requires --build " + ", ".join(studio_since("s4")))
    build = BUILDS[opt.build]
    emulator = STUDIO_QEMU if opt.build in studio_since("studio") else QEMU
    for item in (emulator, IMG, MCOPY, TEMPLATE, build / "autoexec.bin", build / "ML/README"):
        check_file(item)
    check_file(ROM / "ROM1.BIN", 16 * 1024**2)
    sf = ROM / "SFDATA.BIN"
    if not opt.probe:
        if not sf.is_file():
            print("缺少本机串行闪存备份 private\\rom\\SFDATA.BIN（8 MiB）。")
            print("这是整机仿真所需的菜单资源。先用 previews\\zh1\\index.html 预览中英文。")
            return 3
        check_file(sf, 8 * 1024**2)
        with sf.open("rb") as f:
            if len(set(f.read())) < 3:
                raise RuntimeError("SFDATA.BIN 内容为空，不能用空白文件代替相机资源。")
    libs = HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ["LD_LIBRARY_PATH"] = f"{libs}:{libs}/pulseaudio"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    os.environ["QEMU_AUDIO_DRV"] = "none"
    window = not (opt.test or opt.probe)
    with tempfile.TemporaryDirectory(prefix="run-", dir=HOME) as temp, tempfile.TemporaryFile() as log:
        work = Path(temp)
        cam = work / "700D"
        cam.mkdir()
        shutil.copyfile(ROM / "ROM1.BIN", cam / "ROM1.BIN")
        if opt.probe:
            with (cam / "SFDATA.BIN").open("wb") as file:
                file.truncate(8 * 1024**2)
        else:
            shutil.copyfile(sf, cam / "SFDATA.BIN")
        make_card(work, build)
        os.environ["QEMU_EOS_WORKDIR"] = temp
        print("正在启动 EOS 700D 1.1.5   " + opt.build, flush=True)
        args = [emulator, "-name", "EOS 700D - " + opt.build, "-M", "700D,firmware=boot=1",
                "-drive", "if=sd,file=sd.img,format=raw,snapshot=on",
                "-drive", "if=ide,file=cf.img,format=raw,snapshot=on",
                "-serial", "null", "-nic", "none", "-monitor", "stdio",
                "-display", "sdl" if window else "none"]
        with subprocess.Popen(args, cwd=work, stdout=subprocess.DEVNULL,
                              stderr=log, stdin=subprocess.PIPE) as proc:
            try:
                print("请等待自动切换到拍照 M 档。", flush=True)
                result = start_camera(proc, work, log, opt.probe)
                if result or opt.probe:
                    return result
                if opt.test:
                    return capture(proc, work, opt.build)
                if opt.gallery:
                    from studio_check import rgb
                    from s8_detect import dashboard
                    # Windowed SDL can advance more slowly than headless QEMU.
                    # Observe the current page before sending each key in the
                    # disposable emulator, and never send SET twice.
                    accent=bytes((213,182,0))
                    tab_x,tab_y,dot_y=(65,89,307) if opt.build in studio_since("s5") else (174,64,285)
                    opened=entered=False
                    warn_after=time.monotonic()+1
                    for _ in range(45):
                        pic=frame(proc,work)
                        if rgb(pic,tab_x,tab_y)==accent and rgb(pic,265,dot_y)==accent:
                            guide=f"{opt.build.upper()} 胶片栏目。左右切栏目，[ 和 ] 换卷，上下切分类" if opt.build in studio_since("s5") else "S4 胶片菜单。方向键换卷或切分类"
                            print(f"已打开 {guide}，Q 切换列表，Delete 退出菜单，F10 关机。", flush=True)
                            return proc.wait()
                        if not opened and dashboard(pic):
                            press(proc,"delete",1.5)
                            opened=True
                        elif not entered and rgb(pic,20,75)==accent and rgb(pic,687,75)==accent:
                            press(proc,"spc",1.0)
                            entered=True
                        elif opened and not entered and time.monotonic()>=warn_after:
                            # Recognize the white Magic Lantern splash on black.
                            title=pic[2160*57:2160*94:3]
                            if rgb(pic,20,75)==bytes(3) and title.count(0)>18000 and sum(v>185 for v in title)>900:
                                press(proc,"right",1.2)
                                warn_after=time.monotonic()+1.0
                                continue
                        time.sleep(0.25)
                if opt.build in studio_since("studio"):
                    print("请稍等片刻。仪表出现后按 Delete，有提示时按右键。快捷页首项是胶片。",flush=True)
                if opt.build in studio_since("s10"):
                    print("待机按 Q 开六格，方括号调节，空格确认，M 返回。待机四向键直达，胶片页 I 选用户风格。",flush=True)
                if opt.build=="s4":
                    print("胶卷页左右选片，上下换分类，M 返回快捷页。",flush=True)
                if opt.build in studio_since("s5"):
                    print("胶片页左右切栏目，[ 和 ] 换卷，上下切分类，M 返回快捷页。",flush=True)
                if opt.build in studio_since("s6"):
                    print("按 L 取景，长按空格直至选片条出现，或在取景的胶片页按 P。用 [ ] 或上下键换片，空格保留，M 取消。",flush=True)
                elif opt.build in ("s3","s4","s5"):
                    print("胶片页 Q 切换视图。拍照时按 L 取景，按住空格再按 [ 或 ] 选片。空格保留，M 取消。",flush=True)
                print("按 Delete 打开魔灯。方向键选择，空格确认，Q 展开，F10 关机。",
                      flush=True)
                if proc.wait():
                    raise RuntimeError("QEMU 停止。检查 WSLg、ROM 版本及闪存备份。")
                return 0
            finally:
                if os.environ.get("EOS_LOCAL_LOG") == "1":
                    dest = PROJECT / "private" / "emulation"
                    if opt.build in studio_since("s29a"):
                        dest = dest / "runs" / opt.build
                    dest.mkdir(parents=True, exist_ok=True)
                    (dest / (opt.build + ".log")).write_bytes(os.pread(log.fileno(), 4000000, 0))
                    if (work / "screen.ppm").exists():
                        shutil.copyfile(work / "screen.ppm", dest / (opt.build + ".ppm"))
                if proc.poll() is None:
                    try:
                        send(proc, "quit")
                        proc.wait(timeout=4)
                    except (BrokenPipeError, subprocess.TimeoutExpired):
                        proc.kill()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit("仿真未完成  " + str(exc))
