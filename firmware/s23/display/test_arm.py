#!/usr/bin/env python3
"""Compare the S23 ARM partial raster against full redraws on a private copy.

source ~/ml700d-work/env.sh
python3 -B firmware/s23/display/test_arm.py
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

project = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(project/'emulation'))
import s15_surface_test as surface

arm = surface.arm
arm.TEMP = 0x160000
arm.RETURN = 0x170000


class Screen(surface.Display):
    def call(self, name, *args, **options):
        result = super().call(name, *args, **options)
        if name == "panel_render":
            theme = self.word(args[0] + 15*4)
            assert super().call("s23_sentinels", theme), ("Invalid sentinel", theme)
        return result


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--base', choices=['s21', 's23'], default='s23')
base = parser.parse_args().base
source = Path((surface.WORK / (base+'.path')).read_text().strip())
with tempfile.TemporaryDirectory(prefix="studio-s23-panel-", dir=surface.WORK) as tmp:
    tree = Path(tmp)/'test'
    shutil.copytree(source, tree)
    for name in ('dashboard.inc', 'surface.inc'):
        shutil.copyfile(project/'firmware/s23/src/display'/name, tree/'src'/name)
    with (tree/'src/dashboard.inc').open('a') as f:
        f.write("""
unsigned s15_dirty_test(struct dash_data *d,struct dash_data *last)
{
    return panel_dirty(d,last) | (d->tv!=last->tv) | ((d->av!=last->av)<<1) |
           ((d->iso!=last->iso)<<2) | ((d->ae!=last->ae)<<3);
}
int s23_sentinels(int theme) { return panel_intact(theme); }
""")
    arm.DIR = tree/"platform/700D.115/build"
    arm.CARD = arm.DIR/"zip"
    process = subprocess.run(
        ["make", "-j4", "CONFIG_QEMU=n", "VERSION=700D.115-PANELTEST",
         'ARM_BINPATH='+os.environ['ARM_BINPATH'], 'build/autoexec.bin'],
        cwd=arm.DIR.parent, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if process.returncode:
        print(process.stdout[-3500:])
        process.check_returncode()
    shutil.copyfile(arm.DIR/'autoexec.bin', arm.CARD/'autoexec.bin')
    for theme in (1,2,3):
        screen = Screen()
        for lang in (0,1):
            screen.sample(theme, lang)
