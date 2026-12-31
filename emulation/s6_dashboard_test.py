#!/usr/bin/env python3
"""Test S6 dashboard updates and touch recovery in the local 700D QEMU.

From the project root in WSL: python3 -B emulation/s6_dashboard_test.py
Requires the existing S6 source tree, built package and local emulator.
Only the temporary copy sees synthetic exposure values and touch events.
No lens, touchscreen hardware or physical card is involved.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.dont_write_bytecode = True
import run


def replace(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise RuntimeError(f"无法识别 S6 仪表源码中的 {anchor!r}")
    return text.replace(anchor, replacement)


def instrument(file):
    # The 700D model boots without an EF lens or a touch controller. Drive
    # the actual event and drawing paths, substituting only their inputs.
    text = file.read_text()
    text = replace(text, "int studio_dashboard_event(int key)\n{", """
static volatile unsigned test_case, test_partial, test_full, test_force, test_probe;
int studio_dashboard_event(int key)
{
    if (!gui_menu_shown() && !lv)
    {
        if (key == BGMT_PRESS_SET) key = BGMT_TOUCH_1_FINGER;
        else if (key == BGMT_UNPRESS_SET) key = BGMT_UNTOUCH_1_FINGER;
        else if (key == BGMT_INFO) key = BGMT_TOUCH_1_FINGER; /* lost release */
        else if (key == BGMT_WHEEL_RIGHT)
        {
            test_case = (test_case + 1) % 4;
            studio_dashboard_changed();
            return 0;
        }
        else if (key == BGMT_PRESS_UP || key == BGMT_PRESS_DOWN)
        {
            test_force = key == BGMT_PRESS_UP;
            test_probe = key == BGMT_PRESS_DOWN;
            dash_refresh = 1;
            return 0;
        }
    }
""")
    text = replace(text, "    int full = handoff", """
    unsigned sample = test_case;
    d.lens = 1;
    d.av = sample == 1 ? 56 : sample == 2 ? 110 : 28;
    d.tv += sample < 2 ? 0 : 3 * (sample - 1);
    d.iso = sample < 2 ? 200 : sample == 2 ? 1600 : 0;
    d.ae = sample < 2 ? 0 : sample == 2 ? 3 : -8;
    int full = handoff""")
    # The final separate probe frame confirms that both code paths ran.
    # None of the compared images have test markers or masked pixels.
    text = replace(text, "    if (full) dash_render(&d);", """
    if (full)
    {
        dash_render(&d);
        if (test_probe && test_partial == 14 && test_full == 14)
            bmp_fill(DASH_ACCENT, 704, 12, 8, 8);
    }""")
    text = replace(text, "    last = d;", """
    if (!full && sample && changed == (sample == 1 ? 2 : 15))
        test_partial |= 1u << sample;
    if (full && test_force)
    {
        test_full |= 1u << sample;
        test_force = 0;
    }
    last = d;""")
    file.write_text(text)


def build_private(folder):
    source = Path((Path.home() / "ml700d-work/s6.path").read_text().strip())
    copy = folder / "work"
    shutil.copytree(source, copy)
    inc = copy / "src/dashboard.inc"
    if inc.read_text() != (run.PROJECT / "firmware/s6/src/dashboard.inc").read_text():
        raise RuntimeError("WSL 的 S6 源码与当前仪表不一致，请先完成 S6 构建。")
    instrument(inc)
    platform = copy / "platform/700D.115"
    command = """
        set -e
        . "$HOME/ml700d-work/env.sh"
        make -s -j4 CONFIG_QEMU=n VERSION=700D.115-S6-TEST ARM_BINPATH="$ARM_BINPATH" \
             build/autoexec.bin build/700D_115.sym
    """
    result = subprocess.run(["bash", "-c", command], cwd=platform, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace")
    if result.returncode:
        raise RuntimeError(result.stdout[-3000:])
    package = folder / "test-only"
    shutil.copytree(run.BUILDS["s6"] / "ML", package / "ML")
    for name in ("autoexec.bin", "700D_115.sym"):
        dest = package if name.endswith(".bin") else package / "ML/modules"
        shutil.copyfile(platform / "build" / name, dest / name)
    return package


def pixel(frame, x, y):
    position = 3 * (720 * y + x)
    return frame[position:position + 3]


def dashboard(frame):
    return pixel(frame, 27, 33) == pixel(frame, 28, 438) == bytes((213, 182, 0))


def check(proc, work, output):
    def wait_frame(label, valid, seconds=5):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            image = run.frame(proc, work)
            if valid(image):
                if output:
                    run.save_png(image, output / f"{label}.png")
                print(f"{label:20} {hashlib.sha256(image).hexdigest()[:12]}", flush=True)
                return image
            time.sleep(0.08)
        if output:
            run.save_png(image, output / f"{label}-failed.png")
        raise RuntimeError(f"未能验证 {label}")

    current = wait_frame("00-f2.8", dashboard)
    for index, label in enumerate(("f5.6", "f11", "f2.8-auto"), 1):
        run.press(proc, "bracket_right", 0.4)
        partial = wait_frame(f"{index}-partial-{label}",
                             lambda pic: dashboard(pic) and pic != current)
        run.press(proc, "up", 0.4)
        current = wait_frame(f"{index}-full-{label}", lambda pic: pic == partial)

    def native(pic):
        return run.visible(pic) and not dashboard(pic)

    for key, name in (("spc", "tap"), ("i", "lost-release")):
        run.press(proc, key, 0.3)
        wait_frame(f"{name}-canon", native, 2)
        time.sleep(0.35)
        wait_frame(f"{name}-hold", native, 1)
        wait_frame(f"{name}-restored", lambda pic: pic == current, 8)

    run.press(proc, "q")
    control = wait_frame("q-open", native)
    time.sleep(2.8)
    wait_frame("q-still-open", lambda pic: pic == control)
    run.press(proc, "q")
    wait_frame("q-close", lambda pic: pic == current)
    run.press(proc, "down")
    wait_frame("both-paths-ran", lambda pic: dashboard(pic) and
               pixel(pic, 707, 15) == pixel(pic, 27, 33) != pixel(current, 707, 15))
    print("通过。三组局部更新与完整画面逐像素一致。轻触及丢失抬手均自动恢复，Q 页保持开启。")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true", help="将截图保留在 WSL 的独立临时目录")
    options = parser.parse_args()
    output = None
    if options.save:
        output = Path(tempfile.mkdtemp(prefix="s6-dashboard-frames-", dir=run.HOME))
        print(f"截图目录  {output}", flush=True)
    with tempfile.TemporaryDirectory(prefix="s6-dashboard-", dir=run.HOME) as temp:
        package = build_private(Path(temp))
        # Reuse run.py's headless boot, temporary flash copies and virtual card.
        with patch.dict(run.BUILDS, {"s6": package}), \
                patch.dict(os.environ, {"EOS_LOCAL_LOG": "0"}), \
                patch.object(sys, "argv", ["run.py", "--build", "s6", "--test"]), \
                patch.object(run, "capture", lambda proc, folder, build: check(proc, folder, output)):
            return run.main()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"仪表测试未完成  {exc}")
