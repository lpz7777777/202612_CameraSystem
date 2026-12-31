#!/usr/bin/env python3
"""Release payload, temporary FAT only. Read ELF metrics and verify album integrity."""
import sys, os, tempfile, time, json, shutil, hashlib
from pathlib import Path
import s15_auto as q
from s15_develop import disk
from s10_write_test import WORK
sys.path.append(str(WORK/"env/usr/lib/python3/dist-packages"))
from elftools.elf.elffile import ELFFile

def run(override=None,extra=None,verify=None):
    libs=q.run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",QEMU_AUDIO_DRV="none",SDL_AUDIODRIVER="dummy")
    arm=Path((WORK/"s16.path").read_text().strip())/"platform/700D.115/build"
    root=q.run.PROJECT
    out=Path(tempfile.mkdtemp(prefix="s16-gallery-",dir=root/"private/emulation"))
    print(out,flush=True)
    rel=override or q.run.BUILDS["s16"]
    if override: arm=override.parent
    assert (arm/"autoexec.bin").read_bytes()==(rel/"autoexec.bin").read_bytes()
    with (arm/"magiclantern").open("rb") as fp:
        symbols=ELFFile(fp).get_section_by_name(".symtab")
        fields={}
        for name in ("pview_count","lab_viewing","pview_bmp","pview_pos","pv_zoom","pv_source","pv_info","pv_kind","pv_tiles","pv_loaded","pv_detail","pv_uses","pv_dx","pv_dy","pview_fallbacks","pview_hits","pv_presented","pview_leave","gui_state","pic_quality","pv_ticket","pv_request"):
            sym=symbols.get_symbol_by_name(name)
            if sym:fields[name]=(sym[0]["st_value"],4)
    if extra: fields.update(extra)
    inputs=[r for r in json.loads((root/"private/organization/s16-photo-backup.json").read_text())
            if r["Path"].endswith(".JPG")][:11]
    with q.virtual_body(rel) as folder:
        base=folder/"DCIM/100CANON"
        base.mkdir(parents=True)
        for r in inputs:
            f=root/r["Backup"].replace("\\","/")
            shutil.copyfile(f,base/f.name)
        # Exclude non-DCF data and a missing JPEG, even with an orphaned PV.
        (base/"CHECK.JPG").write_bytes(b"TN"*500)
        shutil.copyfile(root/"private/camera/s15a-new/DCIM/100CANON/IMG_3091.CR2",base/"IMG_3092.CR2")
        disk(folder,"mcopy","-so",base.parent,"::")
        shutil.copytree(root/"private/settings/s16",folder/"SETTINGS")
        disk(folder,"mcopy","-so",folder/"SETTINGS","::ML")
        with q.observe(folder,out,fields) as (key,snap,read):
            def wait(label,cond,timeout=22):
                stop=time.monotonic()+timeout
                while True:
                    state=read(*fields)
                    if cond(state):
                        if verify: verify(label,read,state)
                        print(label,state)
                        snap(label)
                        return state
                    if time.monotonic()>stop:
                        snap("failed-"+label)
                        raise RuntimeError(label+" "+str(state))
                    time.sleep(.16)
            key("9",5.5)
            key("p",.55)
            wait("open",lambda s:s["lab_viewing"] and s["pview_count"]==11 and s["pv_presented"])
            wait("warm",lambda s:s["pv_loaded"] and not s["pv_kind"],45)
            key("left",.45)
            wait("preloaded",lambda s:s["pview_pos"]==1 and s["pv_uses"]>0)
            key("i",.5)
            wait("info",lambda s:s["pv_info"]==1)
            key("q",1.5)
            wait("grid",lambda s:s["pv_zoom"]==0xffffffff and s["pv_tiles"]>=9)
            key("right",.45)
            wait("grid-right",lambda s:s["pview_pos"]==2)
            key("spc",.65)
            wait("selected",lambda s:s["pv_zoom"]==0 and s["pview_pos"]==2 and not s["pv_kind"])
            key("z",.42)
            key("z",.31)
            key("z",.33)
            key("right",.38)
            key("down",.35)
            wait("zoom",lambda s:s["pv_zoom"]==3 and s["pv_dx"] and s["pv_dy"])
            wait("detail",lambda s:s["pv_kind"]==3 and s["pv_detail"],50)
            key("x",.45)
            wait("four",lambda s:s["pv_zoom"]==2)
            key("spc",.8)
            wait("fit",lambda s:not s["pv_zoom"] and not s["pv_dx"] and not s["pv_dy"])
            key("p",1.35)
            wait("canon",lambda s:not s["lab_viewing"] and s["gui_state"]==1)
            key("p",1.2)
            key("p",1.6)
            wait("again",lambda s:s["lab_viewing"] and s["pv_presented"])
            key("m",1.4)
            wait("exit",lambda s:not s["lab_viewing"] and not s["gui_state"])
        export=folder/"export"
        export.mkdir()
        disk(folder,"mcopy","-s","::DCIM",export)
        disk(folder,"mcopy","-s","::ML/FILM",export)
        for p in base.iterdir():
            assert (export/"DCIM/100CANON"/p.name).read_bytes()==p.read_bytes()
        log=(export/"FILM/VIEW.LOG").read_text()
        print(log)
        assert log.count("V00")==2
        assert not list((export/"FILM").rglob("PV*.BIN"))
        print("PASS history, cache in RAM only, contact sheet, EXIF, zoom/pan/detail, PLAY/MENU, DCIM unchanged")
if __name__=="__main__":run()
