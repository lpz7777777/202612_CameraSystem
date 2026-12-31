#!/usr/bin/env python3
"""Inject lens values and screen damage into a disposable 700D.115 QEMU copy.
Run with --flip to interrupt every single-field aperture frame instead.
No real cards, GUI, ROM edits or changes to the release are needed.
"""
import argparse
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

project = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(project/'emulation'))
import s9_dashboard_test as fixture
from s8_dashboard_test import replace, build_private
import run


def inject(path):
    for name in ('surface.inc', 'dashboard.inc'):
        assert (path.parent/name).read_bytes() == (project/'firmware/s26/src/display'/name).read_bytes()
    fixture.instrument(path, args.flip)
    # Earlier firmware predates the native popup route. Direct two
    # otherwise occupied physical keys to the private test commands.
    router = path.with_name('studio_input.inc')
    router.write_text(replace(router.read_text(),
        'if (!studio_pop_event(event))',
        'if (key!=BGMT_PRESS_LEFT && key!=BGMT_PRESS_UP && !studio_pop_event(event))'))
    # On S26, a presentation request need not recompose the image.
    # Invalidate the private reference to force an independent redraw.
    path.write_text(replace(path.read_text(),
        'test_force = key == BGMT_PRESS_UP;',
        'test_force = key == BGMT_PRESS_UP; if (test_force) dash_committed=0;'))


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--flip', action='store_true')
args = parser.parse_args()
out = Path(tempfile.mkdtemp(prefix='s26-dashboard-',dir=project/'private/emulation'))
print(out,flush=True)
with tempfile.TemporaryDirectory(prefix='s26-dashboard-',dir=run.HOME) as folder:
    test = build_private(Path(folder),'s26',inject)
    with patch.dict(run.BUILDS,{'s26':test}), patch.dict(os.environ,{'EOS_LOCAL_LOG':'0'}), \
         patch.object(sys,'argv',['run.py','--build','s26','--test']), \
         patch.object(run,'capture',lambda proc,work,_:fixture.check(proc,work,out,True,args.flip)):
        sys.exit(run.main())
