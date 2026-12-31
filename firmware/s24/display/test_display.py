#!/usr/bin/env python3
"""Compile the actual S24 dashboard presenter with a fake LCD and timers.

From WSL Ubuntu at the project root:
python3 -B firmware/s24/display/test_display.py
"""
from pathlib import Path
import subprocess
import tempfile

here = Path(__file__).resolve().parent
src = here.parent / 'src' / 'display'
dash = (src/'dashboard.inc').read_text()
panel = (src/'panel.inc').read_text()
dirty = (src/'dirty.inc').read_text()


def part(text, start, end=None):
    assert text.count(start) == 1, start
    first = text.index(start)
    if end is None:
        return text[first:]
    assert text.count(end) == 1, end
    return text[first:text.index(end, first)]


with tempfile.TemporaryDirectory(prefix="studio-screen-") as d:
    temp = Path(d)
    (temp/'controls.inc').write_text(
        part(dash, 'static volatile int dash_visible;', '#define DASH_ACCENT') +
        part(panel, 'struct panel_region {', '#include "dirty.inc"') +
        part(dirty, 'enum { PN_TITLE', 'static void panel_partial') +
        part(panel, 'static int panel_copy('))
    (temp/'present.inc').write_text(part(dash, 'static int dash_present('))
    binary = temp/'test'
    subprocess.run(['gcc', '-std=c11', '-O2', '-g', '-Wall', '-Wextra', '-Werror',
                    '-fno-strict-aliasing', '-fno-omit-frame-pointer', '-no-pie',
                    '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                    '-I', str(temp), '-I', str(src), str(here/'test_display.c'),
                    '-o', str(binary)], check=True)
    subprocess.run([binary], check=True)
