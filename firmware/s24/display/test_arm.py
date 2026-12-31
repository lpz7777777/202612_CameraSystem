#!/usr/bin/env python3
"""Compare the S24 ARM partial raster against full redraws on a private copy.

source ~/ml700d-work/env.sh
python3 -B firmware/s24/display/test_arm.py
"""
import argparse
import os
from pathlib import Path
import shutil
import struct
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
            assert super().call("s24_sentinels", theme), ("Invalid sentinel", theme)
        return result


    def dashboard(self,theme,lang):
        d=arm.TEMP+8192
        last=d+256
        fields="mode tv av iso ae wb kelvin af mm battery lens shots quality lang film theme focus_mode lab compact space eta output paused".split()
        data=dict(zip(fields,(3,88,35,100,0,0,5500,1,18,3,1,9934,0x3070000,lang,"Fuji C200",theme,0,0,0,22421,0,2,0)))
        names=("Original","Kodak Gold 200","Fuji C200","Checking","Adjusted","Fuji Superia X-TRA 400")
        texts={s:self.put(s,d+1024+128*i) for i,s in enumerate(names)}
        self.uc.mem_write(self.sym["ml_language"],arm.UINT.pack(lang))
        def write():
            self.uc.mem_write(d,struct.pack("<23i",*(texts[data[k]] if k=="film" else data[k] for k in fields)))
        def frame():
            return bytes(self.uc.mem_read(arm.DISPLAY,960*480))
        write()
        self.call("panel_render",d,0,1,limit=24_000_000)
        changes=(
            dict(lab=(4<<8)+1,eta=360),dict(lab=(3<<8)+4),dict(eta=300),
            dict(lab=(2<<8)+22,eta=59),dict(eta=58),dict(paused=1),
            dict(paused=0),dict(film=names[5],lab=(2<<8)+33),dict(lab=50,eta=2),
            dict(lab=23,eta=0),dict(lab=27),dict(lab=28),dict(lab=0),
            dict(output=1),dict(output=0),dict(output=2),dict(compact=1),
            dict(space=127),dict(battery=1),dict(space=128),dict(battery=0),
            dict(battery=3),dict(lab=(2<<8)+13,eta=120),dict(film=names[1]),
            dict(paused=1),dict(paused=0,eta=0,lab=0),dict(compact=0),
            dict(space=-1),dict(space=0),dict(space=1023),dict(space=1024),
            dict(space=128001,shots=99999),dict(film=names[0]))
        for sample in changes:
            self.uc.mem_write(last,bytes(self.uc.mem_read(d,92)))
            data.update(sample)
            write()
            old=frame()
            mask=self.call("s15_dirty_test",d,last)
            assert mask
            self.call("panel_render",d,mask,0,limit=24_000_000)
            result=frame()
            self.call("panel_render",d,0,1,limit=24_000_000)
            reference=frame()
            visible=bytearray(old)
            for bit in range(10):
                if mask&(1<<bit):
                    r=self.sym["panel_cells"]+8*(10*(theme-1)+bit)
                    x,y,w,h=struct.unpack("<hhhh",self.uc.mem_read(r,8))
                    assert w and h
                    for row in range(y,y+h):
                        i=row*960+x
                        visible[i:i+w]=result[i:i+w]
            for name,actual in (("shadow",result),("presented",visible)):
                if actual!=reference:
                    diff=[(n%960,n//960) for n,(a,b) in enumerate(zip(actual,reference)) if a!=b]
                    raise AssertionError((name,theme,lang,sample,mask,len(diff),diff[:8],diff[-8:]))
        print("PASS", "ACE"[theme-1], "zh" if lang else "en",len(changes),"S24 status, capacity, minimal, warnings, pauses and ETA frames")

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--tree', type=Path, help="Use a private prebuilt S24 source tree")
source = parser.parse_args().tree or Path((surface.WORK / "s24.path").read_text().strip())
with tempfile.TemporaryDirectory(prefix="studio-s24-panel-", dir=surface.WORK) as tmp:
    tree = Path(tmp)/'test'
    shutil.copytree(source, tree)
    with (tree/'src/dashboard.inc').open('a') as f:
        f.write("""
unsigned s15_dirty_test(struct dash_data *d,struct dash_data *last)
{
    return panel_dirty(d,last) | (d->tv!=last->tv) | ((d->av!=last->av)<<1) |
           ((d->iso!=last->iso)<<2) | ((d->ae!=last->ae)<<3);
}
int s24_sentinels(int theme) { return panel_intact(theme); }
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
            screen.uc.mem_write(arm.TEMP+8192,bytes(512))
            screen.sample(theme, lang)
            screen.dashboard(theme,lang)
