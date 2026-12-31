"""S25 release dashboard, remapped Q grid and single-key native hand-offs.

source ~/ml700d-work/env.sh
python3 -B emulation/s25_dash.py
The release package is copied into temporary virtual cards. QEMU reads
the matching ELF to inspect native GUI states, never writing guest RAM.
"""
import argparse
import os
from pathlib import Path
import shutil
import tempfile

import run
from s4_reboot import virtual_body
from s8_detect import dashboard
from s10_write_test import observe, layout, WATCH
from studio_check import require, rgb

GRID = (6, 3, 4, 1, 0, 5)   # style, quality, drive / WB, ISO, compensation
ORDER = sum(value << (3*i) for i, value in enumerate(GRID))
NATIVE = 'pop_mode pop_closing pop_native gui_state gui_mode lv menu_shown'.split()


def symbols(release, tree):
    fields = layout(release, tree)
    from elftools.elf.elffile import ELFFile
    names = 'pop_id studio_minimal studio_q_order'.split() + NATIVE
    # CURRENT_GUI_MODE from platform/700D.115/consts.h.
    fields['gui_mode'] = (0x2658c, 4)
    with (tree/'platform/700D.115/build/magiclantern').open('rb') as binary:
        table = ELFFile(binary).get_section_by_name('.symtab')
        for name in names:
            if name != 'gui_mode':
                item = table.get_symbol_by_name(name)[0]
                fields[name] = (item['st_value'], item['st_size'])
    return fields


def test(theme, compact, release, fields, out):
    label = theme + ('-minimal' if compact else '-full')
    with tempfile.TemporaryDirectory(prefix='s25-dash-', dir=run.HOME) as tmp:
        build = Path(tmp)/'card'
        shutil.copytree(release, build)
        prefs = build/'ML/SETTINGS/MAGIC.CFG'
        prefs.parent.mkdir(exist_ok=True)
        prefs.write_bytes((f"studio.dash.theme = {1+'ACE'.index(theme)}\r\n"
                           f"studio.minimal = {compact}\r\n"
                           f"studio.q.order = {ORDER}\r\n").encode())
        with virtual_body(build) as folder, observe(folder, out, fields, label) as (key, snap, read):
            home = snap('home')
            require(dashboard(home) == theme, label + ' theme')
            cfg = read('studio_minimal', 'studio_q_order')
            require(cfg == dict(studio_minimal=compact, studio_q_order=ORDER), f'{label} {cfg}')
            x = 91 if theme == 'C' else 507
            require((rgb(home,x,22) == rgb(home,x+5,22)) == bool(compact),
                    label + ' quality separator')
            end = {'A':54, 'C':53, 'E':50}[theme]*2160
            before = read(*WATCH)

            def page(k, mode, field, title, delay=1.1):
                key(k, delay)
                image = snap(title)
                actual = read('pop_mode', 'pop_id')
                require(actual == dict(pop_mode=mode, pop_id=field),
                        f'{label} {title} {actual}')
                require(image[:end] == home[:end], f'{label} {title} top row shifted')

            page('q', 1, GRID[0], 'grid')
            for k, i in zip(('right','right','down','left','left','up'), (1,2,5,4,3,0)):
                page(k, 1, GRID[i], 'cell-'+str(i), .65)
            page('bracket_right', 2, GRID[0], 'style')
            require(read(*WATCH) == before, label + ' unconfirmed property change')

            def handoff(k, title):
                key(k, 2)
                snap(title)
                state = read(*NATIVE)
                closed = not any(state[x] for x in ('pop_mode','pop_closing','pop_native','menu_shown'))
                native = state['lv'] if k == 'l' else (
                    state['gui_mode'] == state['gui_state'] == 1 and not state['lv'])
                require(closed and native, f'{label} {title} {state}')
                key(k, 2)
                require(dashboard(snap(title+'-return')) == theme, f'{label} {title} return')

            handoff('p', 'picker-to-play')
            page('right', 3, 2, 'af')
            handoff('l', 'af-to-lv')
            page('q', 1, GRID[0], 'grid-again')
            handoff('l', 'grid-to-lv')
            page('left', 3, 4, 'drive')
            handoff('p', 'drive-to-play')
            print('PASS', label, 'fixed header, grid order, dial, direct keys, PLAY/LV', flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--themes', default='ACE')
    p.add_argument('--modes', default='01', help='0 full, 1 minimal')
    p.add_argument('--tree', type=Path)
    p.add_argument('--package', type=Path, default=run.PROJECT/'build/700D.115-s25')
    args = p.parse_args()
    libs = run.HOME/'local/usr/lib/x86_64-linux-gnu'
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",
                      QEMU_AUDIO_DRV='none', SDL_AUDIODRIVER='dummy')
    tree = args.tree or Path((Path.home()/'ml700d-work/s25.path').read_text().strip())
    out = Path(tempfile.mkdtemp(prefix='s25-dash-', dir=run.PROJECT/'private/emulation'))
    print(out, flush=True)
    # A parallel build may replace the published release while these six
    # guest boots run. Pin the image first, then check it against its ELF.
    with tempfile.TemporaryDirectory(prefix='s25-released-', dir=run.HOME) as tmp:
        release = Path(tmp)/'release'
        shutil.copytree(args.package, release)
        fields = symbols(release, tree)
        for mode in args.modes:
            for theme in args.themes:
                test(theme, int(mode), release, fields, out)
