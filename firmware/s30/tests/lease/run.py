#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compile S30's camera-side USB implementation against the original host fixture."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
S30 = HERE.parents[1]
PTP = S30.parent / "link/ptp"
TREE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    (Path.home() / "ml700d-work/s30.path").read_text().strip())
SRC = TREE / "src"


def fixture():
    source = (PTP / "check.c").read_text()
    for before, after in [
        ("S29.2", "S30"),
        ("int main(void)", "static void original_checks(void)"),
        ('#include "studio_link.inc"', '''#define CONFIG_INT(name,var,value) int var=value
static int config_dirty;
static int config_autosave=1;
#include "studio_link.inc"'''),
        ("if (stall==3) lab_shooting=1;", """if (stall==3) lab_shooting=1;
 if (stall==4) stopping=1;"""),
        ("if (cancel) sl_toggle(0,1);", """if (stall==4) stopping=1;
 if (stall==5) sl_remember(0,1);
 if (cancel) sl_toggle(0,1);"""),
    ]:
        if source.count(before) != 1:
            raise ValueError(f"Check fixture changed at {before}")
        source = source.replace(before, after)
    return source + "\n" + (HERE / "lease.c").read_text()


def check_integration():
    link = (SRC / "studio_link.inc").read_text()
    io = (SRC / "studio_link_io.inc").read_text()
    init = (SRC / "init.c").read_text()
    menu = (SRC / "menu.c").read_text()
    assert (S30 / "remember.inc").read_text().strip() in link, "Rebuild the S30 tree"
    assert io == (PTP / "studio_link_io.inc").read_text()
    assert init.index("config_load();") < init.index("studio_link_boot();")
    assert "sl_set_key = !IS_FAKE(event) ? get_current_task_id() : 0;" in menu
    assert "config_autosave && (config_dirty || menu_flags_save_dirty) && NOT_RECORDING && !ml_shutdown_requested" in menu
    assert "sl_persistent_menu" in menu
    for name, text in [("studio_link.inc", link), ("studio_link_io.inc", io)]:
        print(name, "sha256", hashlib.sha256(text.encode()).hexdigest(), flush=True)


def check_messages(output):
    samples = 0
    for line in output.splitlines():
        if not line.startswith("{"):
            print(line)
            continue
        status = json.loads(line)
        assert status["magic"] == "SLK1" and status["build"] == "S30"
        if status["token"]:
            assert 0 < status["token"] < 2**31
            assert status["write"] in (0, 1) and status["busy"] in (0, 1)
            assert status["persistent"] in (0, 1)
            if status["persistent"]:
                assert status["ttl"] == 0
            else:
                assert 0 < status["ttl"] <= 600
        else:
            assert set(status) == {"magic", "build", "token", "write"}
            assert status["write"] == 0
        samples += 1
    assert samples >= 20
    print(f"PASS {samples} host-side JSON status checks")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Do not disable assertions")
    check_integration()
    with tempfile.TemporaryDirectory(prefix="s30-lease-") as tmp:
        source = Path(tmp) / "fixture.c"
        binary = Path(tmp) / "check"
        source.write_text(fixture())
        subprocess.run([
            "gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
            "-O2", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
            "-fno-omit-frame-pointer", "-no-pie", "-idirafter", SRC, source, "-o", binary,
        ], check=True)
        result = subprocess.run([binary], check=True, text=True, stdout=subprocess.PIPE)
        check_messages(result.stdout)
        print("PASS GCC ASan/UBSan; no camera, USB, or SD I/O")
