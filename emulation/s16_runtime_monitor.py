#!/usr/bin/env python3
"""Validate the 13 performance readouts and the running role tracker.

Run under the project's WSL environment after building s16. Only a
temporary virtual camera and a read-only copy of the executable are used.
"""
from pathlib import Path
import json, os, re, struct, sys, tempfile
import run
import s15_monitor_test as monitor
from s4_reboot import virtual_body
from s10_write_test import observe, WORK
from s9_menu_test import QuickBody, selected
from studio_check import require
from s8_detect import dashboard


def metrics(build):
    # Same bitmap-font measurement as the S15 test, plus a decimal point.
    glyphs=monitor.alphabet()
    blob=(build/"ML/fonts/argnor28.rbf").read_bytes()
    size,_,height,_,first,_,_,widths,bitmaps=struct.unpack_from("<9I",blob,72)
    idx=ord(".")-first
    start=bitmaps+size*idx
    glyphs.append((".",[sum(((blob[start+y*(size//height)+x//8]>>(x%8))&1)<<y
                            for y in range(height)) for x in range(blob[widths+idx])]))
    return sorted(glyphs,key=lambda pair:-len(pair[1]))


def main(tree=None):
    libs=run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",QEMU_AUDIO_DRV="none",SDL_AUDIODRIVER="dummy")
    sys.path.append(str(WORK/"env/usr/lib/python3/dist-packages"))
    from elftools.elf.elffile import ELFFile
    version=os.environ.get("STUDIO_S15_RELEASE","s16")
    assert version in run.studio_since("s16")
    build=run.BUILDS[version] if tree is None else tree/"platform/700D.115/build/zip"
    if tree is None: tree=Path((WORK/(version+".path")).read_text().strip())
    elf=tree/"platform/700D.115/build/magiclantern"
    require((elf.parent/"autoexec.bin").read_bytes()==(build/"autoexec.bin").read_bytes(),"Mismatched executable")
    fields={}
    with elf.open("rb") as f:
        tab=ELFFile(f).get_section_by_name(".symtab")
        for name in ("ml_reserved_mem","studio_rt_epoch","studio_rt_flips","studio_rt_drops","studio_rt_peak",
                     "studio_rt_denied","studio_paint_full","studio_paint_part","rt_prev","pop_mode"):
            obj=tab.get_symbol_by_name(name)[0]
            fields[name]=(obj["st_value"],obj["st_size"])
        static=tab.get_symbol_by_name("_bss_end")[0]["st_value"]-tab.get_symbol_by_name("_text_start")[0]["st_value"]
    # 700D.115 consts.h, mem.h: MALLOC_STRUCT_ADDR and CONFIG_MALLOC_STRUCT_V2.
    # Ordinary DryOS malloc, separate from AllocateMemory shown on the LCD.
    fields.update(heap_size=(0x4b910,4),heap_peak=(0x4b920,4),heap_used=(0x4b924,4))
    out=Path(tempfile.mkdtemp(prefix=version+"-rt-",dir=run.PROJECT/"private/emulation"))
    print(out,flush=True)
    monitor.BUILD=build
    glyphs=metrics(build)
    pattern=monitor.FORMATS+(r"\d+\.\d / \d+ ms",r"\d+ / \d+",r"\d+ / \d+",r"\d+ KiB / \d+")
    rows={}
    # English S16 labels reach x=350 before translation. Exclude the
    # trailing letters from the numeric ROI of the S15 pixel decoder.
    pixel=monitor.rgb
    monitor.rgb=lambda frame,x,y: pixel(frame,697 if x<364 else x,y)
    with virtual_body(build) as folder, observe(folder,out,fields) as (key,snap,read):
        def state(label):
            info=read(*fields)
            require(info["ml_reserved_mem"]==static,"DryOS reservation differs from ELF")
            require(0<info["heap_used"]<=info["heap_peak"]<info["heap_size"],"DryOS malloc status")
            info["heap_headroom"]=info["heap_size"]-info["heap_peak"]
            require(info["heap_headroom"]>16*1024,"No MEM_LAB shoot-pool headroom")
            rows[label]=info
            print(label,info,flush=True)
            return info
        start=state("home")
        require(start["studio_paint_full"]>=1 and start["studio_rt_peak"]>0,"Runtime inactive")
        for k in ("q","up","left","down","right"):
            key(k,1.35)
            opened=state("open-"+k)
            require(opened["pop_mode"] and opened["rt_prev"]&15==3,"Popup owner "+k)
            snap(k)
            key("m",1.35)
            closed=state("close-"+k)
            require(not closed["pop_mode"] and dashboard(snap("close-"+k)),"Dashboard handoff "+k)
        body=QuickBody(key,snap)
        body.quick("quick",0)
        key("left",.72)
        key("left",.72)
        key("spc",1.1)
        def inspect(name,start,selection):
            frame=snap(name)
            require(selected(frame)==selection,"Monitor selection "+name)
            values=[monitor.value(frame,i,glyphs) for i in range(8)]
            print(name,values,flush=True)
            for i,v in enumerate(values):
                require(re.fullmatch(pattern[start+i],v),f"{name} row {start+i} {v!r}")
            rows[name]=values
        inspect("top",0,0)
        key("up",.85)
        inspect("tail",5,7)
        key("bracket_right",1.3)
        inspect("refresh",5,7)
        require(state("debug")["rt_prev"]&15==2,"Menu owner")
        key("down",.9)
        inspect("wrap",0,0)
        key("q",.9)
        key("delete",1.5)
        final=state("finished")
        require(final["studio_rt_epoch"]>start["studio_rt_epoch"] and
                final["studio_rt_flips"]>start["studio_rt_flips"] and
                dashboard(snap("end")),"Inactive runtime after menu")
    (out/"runtime.json").write_text(json.dumps(rows,indent=2)+"\n")
    print("PASS display handoffs, Q and four popups, all 13 monitor rows, wrap, refresh")


if __name__=="__main__":
    main()
