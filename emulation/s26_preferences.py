#!/usr/bin/env python3
"""S26 aligned reads on one disposable 700D card, two boots."""
import os, sys, tempfile
from pathlib import Path
import s15_auto as q
from s9_menu_test import QuickBody, selected
from studio_check import require

def main():
    libs = q.run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(STUDIO_S15_RELEASE="s26", LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",
                      QEMU_AUDIO_DRV="none", SDL_AUDIODRIVER="dummy")
    out = Path(tempfile.mkdtemp(prefix="s26-pref-", dir=q.run.PROJECT / "private/emulation"))
    sys.path.append(str(q.WORK / "env/usr/lib/python3/dist-packages"))
    from elftools.elf.elffile import ELFFile
    build = q.run.BUILDS["s26"]
    binary = Path((q.WORK/"s26.path").read_text().strip()) / "platform/700D.115/build"
    require((build/"autoexec.bin").read_bytes()==(binary/"autoexec.bin").read_bytes(),"release mismatch")
    fields={}
    with (binary/"magiclantern").open("rb") as elf:
        symbols=ELFFile(elf).get_section_by_name(".symtab")
        for k in "studio_lab_align studio_lab_raw studio_lab_burst studio_lab_io".split():
            v=symbols.get_symbol_by_name(k)
            require(v and len(v)==1, k)
            fields[k]=(v[0]["st_value"],v[0]["st_size"])
    print(out,binary)
    with q.virtual_body(build) as folder:
        with q.observe(folder,out,fields) as (key,snap,read):
            def step(label, seq, **expect):
                for k in seq.split():
                    key(k,1.35 if k=="spc" else .51)
                img=snap(label)
                state=read(*fields)
                print(label,selected(img),state)
                for k,v in expect.items(): require(state[k]==v,k)
                return state
            QuickBody(key,snap).quick("01",7)
            step("02-preferences","spc",studio_lab_align=1)
            step("03-aligned","down "*11,studio_lab_align=1)
            step("04-off","spc",studio_lab_align=0,studio_lab_raw=1,studio_lab_burst=0,studio_lab_io=0)
            step("05-home","delete")
        with q.observe(folder,out,fields,"reboot") as (key,snap,read):
            require(read("studio_lab_align")["studio_lab_align"]==0,"alignment setting not saved")
            print("PASS CR2 aligned read on by default, off via SET and retained across reboot")

if __name__=="__main__":
    main()
