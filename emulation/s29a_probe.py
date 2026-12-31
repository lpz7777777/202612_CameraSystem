"""S29.1 observer test on a disposable 700D, never a mounted camera."""
import os,time,subprocess,shutil,tempfile,sys,struct
from pathlib import Path
import run
from s4_reboot import virtual_body,boot
from studio_check import require
libs=run.HOME / "local/usr/lib/x86_64-linux-gnu"
os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",SDL_AUDIODRIVER="dummy")
out=run.PROJECT/"private/organization/s29a-tests"/sys.argv[1]
out.mkdir(parents=True,exist_ok=False)
build=run.BUILDS['s29a']
with virtual_body(build) as folder:
    sd=folder/'sd.img'
    with sd.open('rb') as f:
        offset=int.from_bytes(f.read(512)[454:458],"little")*512
    def m(x,*args,check=True):
        return subprocess.run([run.MCOPY.parent/x,"-i",f"{sd}@@{offset}",*args],check=check)
    def add(src,dest):
        m('mcopy','-so',src,'::'+dest)
    if 'off' not in sys.argv:
        d=folder/"SETTINGS"
        d.mkdir()
        (d/"JPWATCH.EN").write_bytes(b'1')
        add(d,"ML/")
    if "protect" in sys.argv:
        (folder/"JP000000.BIN").write_bytes(b"leave this untouched")
        add(folder/"JP000000.BIN","ML/LOGS/")
    if "photo" in sys.argv:
        src=run.PROJECT/'private/organization/s28-field/card/DCIM/100CANON'
        data=folder/'DCIM/100CANON'
        data.mkdir(parents=True)
        for n in (3172,3173):
            for ext in ('CR2','JPG'):
                shutil.copyfile(src/f'IMG_{n}.{ext}',data/f'IMG_{n}.{ext}')
        add(data.parent,"")
    with boot(folder,out,"cam") as (key,snap,accent):
        def step(cmds):
            for i,cmd in enumerate(cmds.split(',')):
                if not cmd:continue
                k,_,d=cmd.partition(':')
                if k=='wait':time.sleep(float(d))
                elif k.startswith('@'):
                    snap(k[1:]);print(k,flush=True)
                else:key(k,float(d or 0.55))
        step(sys.argv[2])
    m("mdir","::ML/LOGS")
    m("mcopy","-o","::ML/LOGS/JP*.BIN",out,check=False)
    print("shutdown OK")
