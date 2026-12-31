"""Persist film controls on a disposable virtual 700D card. No hardware I/O."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import run
from studio_check import rgb, require

def check(folder, screens):
    run.make_card(folder, run.BUILDS['s3'])
    sd=folder/'sd.img'
    with sd.open('rb') as f:
        start=int.from_bytes(f.read(512)[454:458],'little')*512
    args=[run.STUDIO_QEMU,'-M','700D,firmware=boot=1',
          '-drive','if=sd,file=sd.img,format=raw',
          '-drive','if=ide,file=cf.img,format=raw,snapshot=on',
          '-serial','null','-nic','none','-monitor','stdio','-display','none']
    for n in (1,2,3):
        with tempfile.TemporaryFile() as log, subprocess.Popen(args,cwd=folder,
                stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=log) as proc:
            def key(k,d=0.8):
                run.press(proc,k,d)
            def snap(k):
                im=run.frame(proc,folder)
                run.save_png(im,screens/f'{n}-{k}.png')
                return im
            try:
                run.start_camera(proc,folder,log,False)
                time.sleep(2.2)
                accent=rgb(snap("start"),27,33)
                if n==1:
                    key('delete',1.4)
                    key('right',1.1)
                    key('spc')
                    key('q')
                    require(rgb(snap('list'),20,84)==accent,"初次切换列表")
                    key('delete',2.3)
                if n==2:
                    # Choose without opening ML at all before shutdown.
                    key('l',2.2)
                    key('spc-bracket_right',1.5)
                    require(rgb(snap("gold"),60,55)==accent,"取景选片")
                    key('spc',1.1)
                    key('l',2.2)
                    snap("chosen")
                if n==3:
                    # The virtual camera resets its MPU, unlike an actual body.
                    key('delete',1.5)
                    snap("quick")
                    key("spc")
                    require(rgb(snap("list"),20,84)==accent,"列表设置未保留")
                    key("up")
                    snap("backup")
                    key("spc",1.6)
                    key("delete",2.2)
                key("f10",0.4)
                require(proc.wait(timeout=12)==0,"模拟器关机")
            finally:
                if proc.poll() is None: proc.kill()
        raw=subprocess.check_output([run.MCOPY.parent/"mtype","-i",f"{sd}@@{start}","::ML/SETTINGS/MAGIC.CFG"])
        cfg={k.strip():v.strip() for k,_,v in (s.partition("=") for s in raw.decode().splitlines())}
        values={k:v for k,v in cfg.items() if k.startswith("studio.")}
        print(n,values,flush=True)
        require(cfg.get("studio.rolls")=="0","视图配置")
        for k in ("studio.film.v1","studio.film.s3"):
            require(bool(int(cfg.get(k,0)))==(n==2),f"第 {n} 次关机后 {k}")

def main():
    libs=run.HOME/'local/usr/lib/x86_64-linux-gnu'
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none", SDL_AUDIODRIVER="dummy")
    root=run.PROJECT/'private/emulation'
    root.mkdir(parents=True,exist_ok=True)
    dest=Path(tempfile.mkdtemp(prefix='s3-reboot-',dir=root))
    print(dest,flush=True)
    with tempfile.TemporaryDirectory(dir=run.HOME) as tmp:
        folder=Path(tmp)
        (folder/'700D').mkdir()
        for name in ('ROM1.BIN','SFDATA.BIN'):
            shutil.copyfile(run.ROM/name,folder/'700D'/name)
        os.environ["QEMU_EOS_WORKDIR"]=tmp
        check(folder,dest)
    print('PASS S3 跨开关机视图偏好、LV 独立保存及恢复原设置')

if __name__=='__main__':
    main()
