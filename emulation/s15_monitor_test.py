#!/usr/bin/env python3
"""Boot the unmodified S15 payload on a temporary EOS 700D, read nine Debug values from pixels."""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import tempfile

import run
from s4_check import crop
from s4_reboot import boot, virtual_body
from s5_check import tab_identity
from s9_menu_test import QuickBody, selected
from studio_check import require, rgb

BUILD = run.BUILDS["s15"]
FORMATS = (
    r"(?:--|\d+%)", r"\d+ / \d+ KiB", r"\d+ / (?:--|\d+) ms", r"\d+%  \d+ px",
    r"\d+ / \d+ kB/s", r"\d+ / \d+ / \d+ ms", r"\d+ / \d+ ms", r"\d+ / \d+  \d+ ms",
    r"\d+ / \d+ / \d+",
)


def alphabet():
    """RBF little-endian rows as vertical bit masks, including glyph sidebearings."""
    data = (BUILD / "ML/fonts/argnor28.rbf").read_bytes()
    size, _, h, _, first, last, _, widths, bitmaps = struct.unpack_from("<9I", data, 72)
    require(h == 28 and size % h == 0, "RBF metrics")
    chars = {}
    for ch in "0123456789%- /KiBkspxm":
        index = ord(ch) - first
        require(0 <= index <= last - first, ch)
        offset = bitmaps + index*size
        chars[ch] = [sum(((data[offset + y*(size//h) + x//8] >> (x % 8)) & 1) << y
                         for y in range(h)) for x in range(data[widths+index])]
    return sorted(chars.items(), key=lambda pair: -len(pair[1]))


def value(frame, row, glyphs):
    """Numerals and units are right-aligned to x=682 at the 28-pixel size."""
    top = 70 + row*43
    bg = rgb(frame, 697, top + 10)
    cols = [sum((rgb(frame, x, top+y) != bg) << y for y in range(28)) for x in range(316, 682)]
    result = ""
    while any(cols):
        for ch, tile in glyphs:
            if cols[-len(tile):] == tile:
                result = ch + result
                del cols[-len(tile):]
                break
        else:
            raise AssertionError(f"row {row}, unexpected glyph before {result!r}, x={len(cols)+316}")
    return result


def check():
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none", SDL_AUDIODRIVER="dummy")
    screens = Path(tempfile.mkdtemp(prefix="s15-monitor-", dir=run.PROJECT / "private/emulation"))
    print(screens, flush=True)

    def binary():
        return hashlib.sha256((BUILD / "autoexec.bin").read_bytes()).hexdigest()

    observations = {"autoexec": binary(), "screens": {}}
    glyphs = alphabet()
    with virtual_body(BUILD) as folder, boot(folder, screens, "body") as (key, snap, accent):
        body = QuickBody(key, snap)
        body.quick("01", 0)
        key("left", .72)
        key("left", .72)
        debug = snap("02-debug")
        require(selected(debug) == 0, "Debug first item")
        key("spc", .95)
        labels = {}

        def inspect(name, position, offset):
            frame = snap(name)
            require(selected(frame) == position-offset, f"{name} selection")
            result = []
            for row in range(8):
                idx = row + offset
                top = 66 + row*43
                left = crop(frame, 51, top, 316, top+36)
                bg = rgb(frame, 697, top+12)
                label = bytes(left[i:i+3] != bg for i in range(0, len(left), 3))
                require(sum(label)>200 and label == labels.setdefault(idx, label), f"{name} label {idx}")
                v = value(frame, row, glyphs)
                require(re.fullmatch(FORMATS[idx], v), f"{name} metric {idx} {v!r}")
                result.append(v)
            print(name, result, flush=True)
            observations["screens"][name] = result
            if not offset:
                require(result[0] == "--" or 0 <= int(result[0][:-1]) <= 100, "CPU range")
                require(0 <= int(result[3].split("%")[0]) <= 100, "partial repaint ratio")
            pixels=int(result[3-offset].split()[1])
            require(0 < pixels <= 720*480, f"Bad dashboard pixel count {pixels}")
            free, largest = map(int, re.findall(r"\d+", result[1-offset]))
            require(0 < largest <= free, "allocator snapshot")
            return result

        inspect("03-top", 0, 0)
        key("down", 1.45)
        inspect("04-down", 1, 0)
        key("up", 1.35)
        inspect("05-up", 0, 0)
        key("up", .8)
        last = inspect("06-bottom", 8, 1)
        key("bracket_right", 1.15)
        refreshed = inspect("07-dial", 8, 1)
        require(all(int(y) >= int(x) for x,y in zip(last[-1].split(" / "), refreshed[-1].split(" / "))),
                "wake counts regressed")
        key("down", .8)
        inspect("08-wrap", 0, 0)
        require(len(set(labels.values())) == len(FORMATS), "nine distinct menu labels")
        key("q", .82)
        back = snap("09-debug-again")
        require(selected(back) == 0 and tab_identity(back, accent) == tab_identity(debug, accent),
                "Q should return to Debug")
        body.close("10-close", "A")

    require(binary() == observations["autoexec"], "new build during monitor test")
    (screens / "measurements.json").write_text(json.dumps(observations, indent=2)+"\n")
    print("PASS Debug, nine metrics, arrows, wrap, dial, Q, close and normal shutdown")


if __name__ == "__main__":
    check()
