#!/usr/bin/env python3
"""Read S10 film bindings and Canon property reports on two virtual boots.

WSL: python3 -B -u emulation/s10_slots_test.py
Set STUDIO_S15_RELEASE to select a build (default s10). No physical card or camera settings are used.
"""
import os
from pathlib import Path
import tempfile

import run
from s4_reboot import read_preferences, virtual_body
from s10_write_test import parameter_release, observe
from studio_check import require

TRIPLE = ("raw_picstyle", "wbs_ba", "wbs_gm")
SLOTS = "studio.film.slots"
ORIGINAL = "studio.film.v1"
VERIFIED = "studio.film.s3"


def check(key, snap, read, first, original=None):
    def state():
        values = read(*TRIPLE)
        return tuple(values[f] for f in TRIPLE)

    def bindings():
        return read("studio_slots")["studio_slots"]

    protected = ("studio_pop_wb_ph", "picstyle_settings")
    profiles = read(*protected)

    def verify(label, expected):
        actual = state()
        require(expected == actual, f"{label} 预期 {expected}，读回 {actual}")
        require(profiles == read(*protected), label + " 白平衡模式或风格设置表出现变化")

    def cycle(label, mask):
        before = state()
        key("i", 0.75)
        snap(label + "-info")
        require(bindings() == mask, f"{label} 预期绑定 {mask}，读回 {bindings()}")
        verify(label + " INFO 应仅调整绑定", before)

    def apply(label, expected):
        key("spc", 1.5)
        snap(label + "-confirmed")
        verify(label, expected)
        print("PASS", label, state(), "slots", bindings(), flush=True)

    if first:
        original = state()
    else:
        # The virtual MPU resets between boots. The stored binding should
        # be available immediately without applying it on boot.
        verify("重启不自动写配方", original)
    require(bindings() == (0 if first else 6), "启动时的胶卷绑定")
    key("delete", 1.35)
    if first:
        key("right", 1.05)
    key("spc", 0.95)
    snap("shelf")
    if first:
        apply("gold-default", (0x81, 4, 0))
        for slot in (1, 2, 3, 0):
            label = "gold-u" + str(slot) if slot else "gold-back-to-default"
            cycle(label, slot)
            apply(label, ((0x20 + slot) if slot else 0x81, 4, 0))
        cycle("gold-next-u1", 1)
        cycle("gold-next-u2", 2)
        apply("gold-keep-u2", (0x22, 4, 0))
        key("bracket_right")
        apply("portra-default", (0x82, 3, -1))
        cycle("portra-u1", 2 | (1 << 2))
        apply("portra-keep-u1", (0x21, 3, -1))
        key("bracket_left")
        apply("gold-isolated", (0x22, 4, 0))
    else:
        apply("gold-reboot", (0x22, 4, 0))
        key("bracket_right")
        apply("portra-reboot", (0x21, 3, -1))
        key("bracket_left")
        key("bracket_left")
        apply("restore", original)
        require(bindings() == 6, "恢复相机设置不应解除独立绑定")
        require(not any(read("studio_film_record", "studio_film_verified").values()),
                "恢复后应清空胶卷还原记录")
    key("delete", 2.2)
    snap("closed")
    return original


def main():
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    version, build, fields = parameter_release()
    root = run.PROJECT / "private/emulation"
    root.mkdir(parents=True, exist_ok=True)
    screens = Path(tempfile.mkdtemp(prefix=version+"-slots-", dir=root))
    print(screens, flush=True)
    with virtual_body(build) as folder:
        with observe(folder, screens, fields, "1") as context:
            original = check(*context, first=True)
        cfg = read_preferences(folder)
        record = int(cfg.get(ORIGINAL, "0"))
        require(int(cfg.get(SLOTS, "0")) == 6, "Gold U2 与 Portra U1 保存")
        require(record and int(cfg.get(VERIFIED, "0")) == (record | (1 << 16)),
                "应保留还原数据与 Gold 生效记录")
        with observe(folder, screens, fields, "2") as context:
            check(*context, first=False, original=original)
        cfg = read_preferences(folder)
        require(int(cfg.get(SLOTS, "0")) == 6 and not int(cfg.get(ORIGINAL, "0"))
                and not int(cfg.get(VERIFIED, "0")), "恢复后配置检查")
    print("PASS INFO 绑定循环、独立选择、跨重启保留、恢复相机设置。")


if __name__ == "__main__":
    main()
