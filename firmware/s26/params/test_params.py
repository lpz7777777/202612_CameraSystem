#!/usr/bin/env python3
"""Host test for the production quick-control and film state machines.

Run from WSL. The synthetic camera in test_params.c only exposes scalar
reports, the settings writers, event delivery and a wrapping 32-bit clock.
"""
from pathlib import Path
import subprocess
import tempfile

here = Path(__file__).resolve().parent
src = here.parent / "src" / "controls"


def extract(code, start, stop):
    assert code.count(start) == code.count(stop) == 1
    return code[code.index(start):code.index(stop)]


popup = (src / "popups.inc").read_text()
film = (src / "film.inc").read_text()
code = "\n".join([
    extract(film, "struct studio_film_settings\n", '#include "film_stock.inc"'),
    extract(film, "enum { FILM_IDLE,", "static int studio_film_pack("),
    extract(film, "static int studio_film_matches(", "static const char *studio_film_blocked("),
    extract(film, "static int studio_film_write_ok(", '#include "film_lv.inc"'),
    extract(film, "static int studio_film_cancelled(int (*allowed)(void))\n{",
            "static void studio_film_task("),
    '#include "popup_params.inc"',
    extract(popup, "extern int studio_popup_host(", "static void pop_frame("),
])
assert "msleep(" not in code and "msleep(" not in (src / "popup_params.inc").read_text()
with tempfile.TemporaryDirectory(prefix="studio-params-") as scratch:
    tmp = Path(scratch)
    (tmp / 'production.inc').write_text(code)
    exe = tmp / 'params'
    subprocess.run([
        "gcc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
        "-Wno-sign-compare", "-Wno-unused-function", "-Wno-unused-variable",
        "-fsanitize=address,undefined", "-fno-omit-frame-pointer", "-no-pie",
        "-I", str(tmp), "-I", str(src), str(here / 'test_params.c'), "-o", str(exe)
    ], check=True)
    subprocess.run([exe], check=True)
