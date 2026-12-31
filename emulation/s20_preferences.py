#!/usr/bin/env python3
"""Exercise the shipping CR2 preference and persistence on disposable cards."""
import os
import tempfile
from pathlib import Path

import run
from s4_reboot import virtual_body, boot, read_preferences
from s9_menu_test import QuickBody, value, selected
from studio_check import require


def main():
    version = os.environ.get("STUDIO_S15_RELEASE", "s20")
    require(version in run.studio_since("s20"), "Requires S20 or later")
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    out = Path(tempfile.mkdtemp(prefix=version+"-raw-menu-", dir=run.PROJECT/"private/emulation"))
    print(out, flush=True)
    with virtual_body(run.BUILDS[version]) as folder:
        previous = None
        for before, after in [(1, 0), (0, 1)]:
            with boot(folder, out, str(before)) as (key, snap, _):
                body = QuickBody(key, snap)
                body.prefs("open", 0)
                for _ in range(9):
                    key("down", .4)
                old = snap("raw")
                row = selected(old)
                require(row is not None, "CR2 row missing")
                if previous is not None:
                    require(previous == value(old, row), "Different choice after restart")
                key("spc", .85)
                end = snap("toggle")
                require(selected(end) == row and value(end, row) != value(old, row),
                        "SET did not toggle in place")
                previous = value(end, row)
                body.close("done", "A")
            config = read_preferences(folder)
            print("saved", before, "->", after, config, flush=True)
            require(config.get("studio.lab.raw", "1") == str(after), "Persistence failure")
            require(config.get("studio.lab.auto", "1") == "1", "Changed JPEG auto")
    print("PASS", version.upper(), "CR2 switch, defaults, persistence and independence from JPEG auto")


if __name__ == "__main__":
    main()
