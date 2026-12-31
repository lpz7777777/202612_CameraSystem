#!/usr/bin/env python3
"""S8 injected-input tests, on a disposable 700D virtual card only.

WSL: python3 -B emulation/s8_dashboard_test.py --save
[ selects the next dashboard, ] cycles exposure cases, Right cycles stocks.
Up forces a full draw. Down requests a separate branch-coverage probe.
SET simulates a tap and INFO simulates a lost touch release. The simulated
lens values and key mappings exist only in a temporary copy of shoot.c.
"""
import argparse
import hashlib
import json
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
        raise RuntimeError(f"无法识别 S8 仪表源码中的 {anchor!r}")
    return text.replace(anchor, replacement)


def instrument(file):
    text = file.read_text()
    stocks = json.loads((run.PROJECT / "firmware/s3/stocks.json").read_text())
    names = ", ".join(json.dumps(s["name"]) for s in stocks)
    text = replace(text, "int studio_dashboard_event(int key)\n{", """
static volatile unsigned test_theme, test_case, test_stock;
static volatile unsigned test_partial, test_full, test_force, test_probe;
int studio_dashboard_event(int key)
{
    if (!gui_menu_shown() && !lv)
    {
        if (key == BGMT_PRESS_SET) key = BGMT_TOUCH_1_FINGER;
        else if (key == BGMT_UNPRESS_SET) key = BGMT_UNTOUCH_1_FINGER;
        else if (key == BGMT_INFO) key = BGMT_TOUCH_1_FINGER;
        else if (key == BGMT_WHEEL_LEFT)
        {
            test_case = test_stock = test_probe = test_force = 0;
            test_partial = test_full = 0;
            test_theme = 1 + test_theme % 3;
            dash_refresh = 1;
            studio_dashboard_changed();
            return 0;
        }
        else if (key == BGMT_WHEEL_RIGHT)
        {
            test_case = (test_case + 1) % 4;
            studio_dashboard_changed();
            return 0;
        }
        else if (key == BGMT_PRESS_RIGHT)
        {
            test_stock = (test_stock + 1) % 10;
            studio_dashboard_changed();
            return 0;
        }
        else if (key == BGMT_PRESS_UP || key == BGMT_PRESS_DOWN)
        {
            test_force = key == BGMT_PRESS_UP;
            test_probe = key == BGMT_PRESS_DOWN;
            dash_refresh = 1;
            studio_dashboard_changed();
            return 0;
        }
    }
""")
    text = replace(text, "    int full = handoff", """
    static const char *const test_names[] = { NAMES };
    static const int test_av[] = {28, 56, 160, 14};
    static const int test_tv[] = {120, 120, 152, 52};
    static const int test_iso[] = {400, 400, 12800, 0};
    static const int test_ae[] = {0, 0, 3, -10};
    unsigned sample = test_case;
    d.theme = test_theme;
    if (test_theme)
    {
        d.mode = SHOOTMODE_AV;
        d.lens = d.af = 1;
        d.focus_mode = AF_MODE_ONE_SHOT;
        d.mm = 50;
        d.shots = 628;
        d.battery = 3;
        d.quality = 0x60000;
        d.wb = WB_AUTO;
        d.kelvin = 0;
        d.film = test_names[test_stock];
        d.av = test_av[sample];
        d.tv = test_tv[sample];
        d.iso = test_iso[sample];
        d.ae = test_ae[sample];
    }
    int full = handoff""".replace("NAMES", names))
    # Never mask any pixels in the compared frames. On a subsequent frame
    # mark exactly which of the eight instrumented branches actually ran.
    text = replace(text, "    last = d;", """
    if (test_theme && !full && changed == (sample == 1 ? 2 : 15))
        test_partial |= 1u << sample;
    if (test_theme && full && test_force)
    {
        test_full |= 1u << sample;
        test_force = 0;
    }
    if (test_probe && full)
    {
        unsigned bits = (test_full << 4) | test_partial;
        for (int bit = 0; bit < 8; ++bit)
            bmp_fill((bits & (1u << bit)) ? COLOR_YELLOW : COLOR_RED,
                     620 + 10*bit, 12, 8, 8);
    }
    last = d;""")
    file.write_text(text)


def build_private(folder, version="s8", modify=None):
    source = Path((Path.home() / f"ml700d-work/{version}.path").read_text().strip())
    copy = folder / "work"
    shutil.copytree(source, copy)
    (modify or instrument)(copy / "src/dashboard.inc")
    platform = copy / "platform/700D.115"
    command = """
        set -e
        . "$HOME/ml700d-work/env.sh"
        make -s -j4 CONFIG_QEMU=n VERSION=700D.115-S8-TEST ARM_BINPATH="$ARM_BINPATH" \
             build/autoexec.bin build/700D_115.sym
    """
    command = command.replace("115-S8-TEST", "115-" + version.upper() + "-TEST")
    result = subprocess.run(["bash", "-c", command], cwd=platform, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace")
    if result.returncode:
        raise RuntimeError(result.stdout[-3000:])
    package = folder / "test-only"
    shutil.copytree(run.BUILDS[version] / "ML", package / "ML")
    for name in ("autoexec.bin", "700D_115.sym"):
        dest = package if name.endswith(".bin") else package / "ML/modules"
        shutil.copyfile(platform / "build" / name, dest / name)
    if (package / "autoexec.bin").read_bytes() == (run.BUILDS[version] / "autoexec.bin").read_bytes():
        raise RuntimeError("测试构建未重新编译")
    return package


def check(proc, work, output, samples_only, initial="classic"):
    from s8_detect import dashboard

    def wait_frame(label, valid, seconds=5):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            pic = run.frame(proc, work)
            if valid(pic):
                if output:
                    run.save_png(pic, output / f"{label}.png")
                print(f"{label:23} {hashlib.sha256(pic).hexdigest()[:12]}", flush=True)
                return pic
            time.sleep(0.08)
        if output:
            run.save_png(pic, output / f"{label}-failed.png")
        raise RuntimeError(f"未能验证 {label}，识别画面为 {dashboard(pic)}")

    def key(name, delay=0.36):
        run.press(proc, name, delay)

    def native(pic):
        return run.visible(pic) and not dashboard(pic)

    def probe(pic):
        return all(pic[i:i+3] == bytes((213,182,0))
                   for i in range(3*(15*720+623), 3*(15*720+703), 30))

    wait_frame(initial+"-initial", lambda pic: dashboard(pic) == initial, 8)
    # Capture all three reference views before exercising the extra paths.
    references = {}
    for theme in "ACE":
        key("bracket_left", .6)
        references[theme] = wait_frame(theme, lambda pic: dashboard(pic) == theme)
    if samples_only:
        print("三张模拟镜头样张已保存，未运行额外的局部刷新与触控测试。")
        return 0
    for theme in "ACE":
        key("bracket_left", .6)
        original = current = wait_frame(theme+"-return", lambda pic: pic == references[theme])
        for label in ("f5.6", "f16", "f1.4-auto", "f2.8"):
            key("bracket_right")
            partial = wait_frame(f"{theme}-partial-{label}",
                                 lambda pic: dashboard(pic) == theme and pic != current)
            key("up")
            current = wait_frame(f"{theme}-full-{label}", lambda pic: pic == partial)
        if current != original:
            raise RuntimeError(f"{theme} 的曝光循环未还原初始画面")
        if theme == "C":
            for i in range(1, 11):
                key("right")
                current = wait_frame(f"{theme}-stock-{i%10:02}",
                    lambda pic: dashboard(pic) == theme and pic != current)
            if current != original:
                raise RuntimeError("胶卷循环未还原 Gold 200")

        for button, name in (("spc", "tap"), ("i", "lost-release")):
            key(button, .3)
            wait_frame(f"{theme}-{name}-canon", native, 2)
            time.sleep(.35)
            wait_frame(f"{theme}-{name}-hold", native, 1)
            wait_frame(f"{theme}-{name}-restored", lambda pic: pic == current, 8)
        key("q", .7)
        control = wait_frame(f"{theme}-q-open", native)
        time.sleep(2.8)
        wait_frame(f"{theme}-q-still-open", lambda pic: pic == control)
        key("q", .7)
        wait_frame(f"{theme}-q-close", lambda pic: pic == current)
        key("down")
        wait_frame(f"{theme}-coverage", lambda pic: probe(pic) and not probe(current))
    print("PASS A/C/E 共 12 组局部与整页绘制逐像素一致，换卷、轻触、丢失抬手、Q 页面保持和恢复通过。")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true", help="将截图保存到 private/emulation 下的独立目录")
    parser.add_argument("--samples-only", action="store_true", help="仅生成 A、C、E 三张模拟镜头样张")
    options = parser.parse_args()
    output = None
    if options.save or options.samples_only:
        root = run.PROJECT / "private/emulation"
        root.mkdir(parents=True, exist_ok=True)
        output = Path(tempfile.mkdtemp(prefix="s8-dashboard-", dir=root))
        print(f"截图目录  {output}", flush=True)
    with tempfile.TemporaryDirectory(prefix="s8-dashboard-", dir=run.HOME) as temp:
        package = build_private(Path(temp))
        with patch.dict(run.BUILDS, {"s8": package}), \
                patch.dict(os.environ, {"EOS_LOCAL_LOG": "0"}), \
                patch.object(sys, "argv", ["run.py", "--build", "s8", "--test"]), \
                patch.object(run, "capture", lambda proc, folder, build: check(proc, folder, output, options.samples_only)):
            return run.main()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"仪表测试未完成  {exc}")
