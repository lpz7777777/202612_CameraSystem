#!/usr/bin/env python3
"""WSL host-only guard checks. Uses the existing S20 build tree read-only.

This tests callback and worker branch behavior, not real camera power loss.
Run with python3 -B firmware/s21/shutdown/test_shutdown.py from project root.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import subprocess
import sys

here = Path(__file__).resolve().parent
source = Path((Path.home()/"ml700d-work/s20.path").read_text().strip())/"src"


def function(s, signature):
    at = s.index(signature)
    return s[at:s.index("\n}", at)+2] + "\n"


def main():
    with TemporaryDirectory(prefix="s21-power-") as name:
        root = Path(name)
        src = root/"src"
        src.mkdir()
        for f in ("gui-common.c", "tasks.c", "runtime.inc", "lab.inc", "lab_shot.inc",
                  "lab_errors.inc", "pause.inc"):
            shutil.copyfile(source/f, src/f)
        subprocess.run([sys.executable, "-B", here/"apply.py"], cwd=root, check=True)
        tasks = (src/"tasks.c").read_text()
        gui = (src/"gui-common.c").read_text()
        lab = (src/"lab.inc").read_text()
        events = gui[gui.index("    if (event->param == GMT_GUICMD_START_AS_CHECK"):
                     gui.index("    if (LV_PAUSED && event->param")]
        tests = [
            (here/"test_shutdown.c").read_text().split("// HERE")[0],
            function(gui, "void reset_pre_shutdown_flag_step()"),
            function(gui, "int studio_film_powering_off(void)"),
            "static int lab_stopping(void) {return studio_film_powering_off() || !ml_started;}\n",
            '#include "power_gate.inc"\n',
            "static int on_gui(struct event *event) {\n"+events+"return 1;\n}\n",
            function(tasks, "PROP_HANDLER(PROP_TERMINATE_SHUT_REQ)"),
            function(tasks, "PROP_HANDLER(PROP_ABORT)"),
            function(lab, "static int lab_abort(unsigned token)\n"),
            function(lab, "static int lab_pause(unsigned token,int commit)"),
            function(lab, "static int lab_flush(struct lab_io *io)"),
            (here/"test_shutdown.c").read_text().split("// HERE")[1],
        ]
        (src/"check.c").write_text("\n".join(tests))
        subprocess.run(["gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-fno-omit-frame-pointer", "-no-pie", "check.c", "-o", "check"],
                       cwd=src, check=True)
        subprocess.run([src/"check"], cwd=src, check=True)


if __name__ == "__main__":
    main()
