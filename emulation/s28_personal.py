#!/usr/bin/env python3
"""Profiles and personal layout on one disposable 700D card, two boots."""
import os, sys, tempfile
from pathlib import Path
import s15_auto as q
from s9_menu_test import QuickBody, selected
from studio_check import require

def main():
    libs = q.run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(STUDIO_S15_RELEASE="s28", LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",
                      QEMU_AUDIO_DRV="none", SDL_AUDIODRIVER="dummy")
    out = Path(tempfile.mkdtemp(prefix="s28-personal-", dir=q.run.PROJECT / "private/emulation"))
    sys.path.append(str(q.WORK / "env/usr/lib/python3/dist-packages"))
    from elftools.elf.elffile import ELFFile
    build = q.run.BUILDS["s28"]
    binary = Path((q.WORK/"s28.path").read_text().strip()) / "platform/700D.115/build"
    require((build/"autoexec.bin").read_bytes()==(binary/"autoexec.bin").read_bytes(),"release mismatch")
    fields={}
    with (binary/"magiclantern").open("rb") as elf:
        symbols=ELFFile(elf).get_section_by_name(".symtab")
        for k in "shelf_category bank pop_mode st_timings studio_stars studio_recent scene_a studio_minimal studio_q_order quick_order studio_dash_theme scene_pending studio_film_busy".split():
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
                state=read(*(f for f in fields if f!="st_timings"))
                print(label,selected(img),state)
                for k,v in expect.items(): require(state[k]==v,k)
                return state
            QuickBody(key,snap).quick("01",2)
            start=step("02-profiles","spc",studio_recent=0)
            loaded=step("03-street","down spc",studio_recent=6,studio_minimal=1,scene_pending=0,studio_film_busy=0)
            step("04-favorite","down down bracket_right down spc",studio_stars=4,studio_recent=6)
            step("05-layout","q down spc")
            step("06-edit","spc down down bracket_right",studio_minimal=0,studio_q_order=0x2c681)
            step("07-swap","down down bracket_right",quick_order=0xfac681)
            step("08-arm","q up spc up up spc",scene_a=start["scene_a"])
            saved=step("09-save","spc")
            require(saved["scene_a"]!=loaded["scene_a"] and saved["scene_a"]>>13==0x2c681,"saved layout")
            step("10-home","q delete")
            page=QuickBody(key,snap).quick("11",0)
            step("12-center","spc")
            step("13-leave","q delete")
        with q.observe(folder,out,fields,"reboot") as (key,snap,read):
            current=read(*(f for f in fields if f!="st_timings"))
            for name in ("quick_order","studio_q_order","studio_stars","studio_recent","scene_a"):
                require(current[name]==saved[name],name+" did not persist")
            QuickBody(key,snap).quick("14",0)
            key("spc",1)
            snap("15-reopened")
            key("q")
            key("right",1.5)
            step("16-recent","up",shelf_category=6,studio_recent=6)
            step("17-stars","up",shelf_category=5,studio_stars=4,studio_recent=6)
            key("left",1.2)
            page=snap("18-quick")
            require(selected(page) is not None,"quick tab")
            for _ in range((2-selected(page))%8):
                key("down",.47)
            step("19-scenes","spc",bank=0)
            step("20-C2","bracket_right down spc",bank=1,studio_dash_theme=2,studio_recent=0x62)
            step("21-C3","up bracket_right down spc",bank=2,studio_dash_theme=3,studio_recent=0x629)
            step("22-recall","up bracket_right down spc",bank=0,studio_dash_theme=1,
                 studio_recent=0x296,studio_minimal=0,studio_q_order=0x2c681)
            step("23-home","q delete",pop_mode=0)
            def timings():
                t=read("st_timings")["st_timings"].to_bytes(64,"little")
                return [int.from_bytes(t[i:i+2],"little") for i in (0,32)]
            start=timings()
            step("24-dial","q bracket_right",pop_mode=2)
            key("shift",1.8)
            step("25-half","",pop_mode=0)
            end=timings()
            print("dial / half samples",start,end)
            require(all(y>x for x,y in zip(start,end)), "input timing")
            print("PASS C2 C3 C1, deduplicated history, favorites filter, wheel and half-press metrics")
            print("PASS C1, confirmed save, favorites, recent, Q slots, Quick order and restart")

if __name__=="__main__":
    main()
