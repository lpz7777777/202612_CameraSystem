#!/usr/bin/env python3
"""Exercise guest live-preview rendering with a private 720x480 UYVY test card.

The 700D emulator lacks a sensor and display DMA. Supply only that source and
clock in an ephemeral tree, and check the actual destination on a simulated
LCD page. The original physical display path is never written. All settings
and file operations occur on the disposable QEMU card.
"""
import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time

import run
from s4_reboot import virtual_body
from s10_write_test import WORK, observe
from studio_check import require

# Source data uses one color per input word, giving 360 tests across the width.
# Repeat one row from a private guest allocation for each of the 480 lines
# to avoid competing with the real LCD output allocation. The handoff is
# diverted into a dedicated test word and never reaches the LCD. The only
# simulated sync callback runs once at the end of the actual overlay tick.
SETUP=r"""
#undef YUV422_LV_BUFFER_DISPLAY_ADDR
static volatile unsigned qt_display;
#define YUV422_LV_BUFFER_DISPLAY_ADDR qt_display
static volatile uintptr_t qt_source;
volatile unsigned qt_starts, qt_steps, qt_state, qt_bad, qt_committed, qt_stock;
static void qt_frame(void)
{
    if (!qt_source)
    {
        uint32_t *p=__mem_malloc(SLV_PITCH+128,MEM_LAB_PIN|MEM_DMA,__FILE__,__LINE__);
        if (!p) {qt_bad=1;return;}
        memset(p,0x5a,SLV_PITCH+128);
        p+=16;
        for (int i=0;i<SLV_PITCH/4;i++) p[i]=0x90673123u + i*0x21412057u;
        qt_source=(uintptr_t)p;
    }
    qt_display=qt_source;
}
"""
STEP=r"""
int studio_lv_step(int zoom)
{
    if (slv_safe() && studio_lv_stock()>0)
    {
        qt_starts++;
        qt_frame();
    }
    ++qt_steps;
    int delay=qt_step(zoom);
    if (slv_ready)
    {
        if (slv_vsync())
        {
            if (qt_display!=slv_out) qt_bad=3;
            ++qt_state;
        }
    }
    if (qt_source && !slv_ready && qt_display!=qt_source) qt_bad=2;
    /* A monitor reading qt_display during qt_step sees the freshly
     * injected source. Latch the pointer and stock at completed sync. */
    qt_committed=qt_display;
    qt_stock=studio_lv_shown;
    return delay;
}
"""
WATCH=("qt_committed","qt_stock","qt_steps","qt_starts","qt_bad","qt_state","studio_lv_ms","studio_lv_frames",
       "studio_lv_status","studio_lv_shown","slv_ready","slv_out","qt_source","qt_display",
       "studio_lv_color","studio_lv_applied","studio_film_busy","gui_state","lv_dispsize","zebra_draw")
S19_WATCH=("lv","studio_film_verified","studio_film_record")


def build(tree, work, option, s19=False):
    arm=tree/"platform/700D.115/build"
    payload=arm/"zip"
    require((arm/"autoexec.bin").read_bytes()==(payload/"autoexec.bin").read_bytes(),"stale test tree")
    p=tree/"src/studio_lv_filter.inc"
    text=p.read_text()
    require(text.count("slv_line(src+360*y,")==1,"unexpected guest source row")
    text=text.replace("static int slv_known(uintptr_t p)\n{",SETUP+"\nstatic int slv_known(uintptr_t p)\n{\n    return p && p==qt_source;\n")
    text=text.replace("display_filter_get_buffers(&src,&ignored);","(void)ignored;")
    text=text.replace("slv_line(src+360*y,","slv_line(src,")
    text=text.replace("int studio_lv_step(int zoom)","static int qt_step(int zoom)")
    if option=="nomem":
        require(text.count("slv_alloc=studio_lv_take();")==1 and
                text.count("slv_alloc=studio_rt_alloc(ST_RT_LIVE,SLV_SIZE+63,MEM_LAB_PIN|MEM_DMA);")==1,
                "unexpected output allocator")
        text=text.replace("slv_alloc=studio_lv_take();","slv_alloc=0;")
        text=text.replace("slv_alloc=studio_rt_alloc(ST_RT_LIVE,SLV_SIZE+63,MEM_LAB_PIN|MEM_DMA);","slv_alloc=0;")
    if option=="slow":
        # Force only the stride decision, retaining the guest's actual row
        # conversion and both output stores. Count calls to the paired kernel.
        anchor="for (unsigned y=0;y<SLV_HEIGHT;y+=slv_stride)"
        require(text.count(anchor)==1 and text.count("slv_line(src,")==1,"unexpected double-row loop")
        text="volatile unsigned qt_pairs;\n"+text.replace(anchor,"slv_stride=2;\n    "+anchor)
        text=text.replace("slv_line(src,","if (slv_stride==2) ++qt_pairs;\n        slv_line(src,")
    step=STEP
    if s19:
        # Ensure native-only mode has a nonzero sentinel. Never simulate a
        # source overwrite on exit, the code must unlink the page on its own.
        step=step.replace("    if (slv_safe()", "    if (lv && !qt_source) qt_frame();\n    if (slv_safe()")
    p.write_text(text+step)
    display=tree/"src/tweaks.c"
    display.write_text(display.read_text().replace("if (slv_vsync()) return CBR_RET_STOP;","/* private test callback */"))
    if option=="corrupt":
        path=payload/"ML/FILM/LIVE.BIN"
        data=bytearray(path.read_bytes())
        data[1]^=1
        path.write_bytes(data)
    tools=WORK/"env/usr/bin"
    cmd=["make","-j6","CONFIG_QEMU=n","VERSION=700D.115-QLIVE",f"ARM_BINPATH={tools}",
         "build/autoexec.bin","build/700D_115.sym"]
    with (work/"make.log").open("w") as f:
        result=subprocess.run(cmd,cwd=arm.parent, stdout=f, stderr=f)
    if result.returncode:
        print((work/"make.log").read_text(errors='replace')[-2000:])
        result.check_returncode()
    for name,dst in (("autoexec.bin",payload),("700D_115.sym",payload/"ML/modules")):
        shutil.copyfile(arm/name,dst/name)
    settings=payload/"ML/SETTINGS"
    settings.mkdir(exist_ok=True)
    cfg="zebra.draw = 0\nstudio.dash.theme = 2\n"
    if option in ("native","always"):
        cfg+="studio.film.color = %d\n" % (0 if option=="native" else 2)
    (settings/"MAGIC.CFG").write_text(cfg)
    from elftools.elf.elffile import ELFFile
    with (arm/"magiclantern").open("rb") as f:
        syms=ELFFile(f).get_section_by_name(".symtab")
        tracked=WATCH+(S19_WATCH if s19 else ())+(("qt_pairs",) if option=="slow" else ())
        fields={name:(syms.get_symbol_by_name(name)[0]["st_value"],4) for name in tracked
                if syms.get_symbol_by_name(name)}
        require(set(tracked)-set(WATCH)<=fields.keys(),"missing test counter")
    return payload,fields


def ref(table):
    def s(v):return (v^128)-128
    line=bytearray()
    for i in range(360):
        u,y,v,z=struct.pack("<I",(0x90673123+i*0x21412057)&0xffffffff)
        def c(x,bias):return max(-128,min(127,(s(x)*table[768]+64)//128+s(table[bias+(y+z)//2])))&255
        line+=bytes((c(u,256),table[y],c(v,512),table[z]))
    return bytes(line)


def exercise(folder,out,fields,option,s19=False):
    looks=(run.PROJECT/"firmware/s10/experiments/looks.bin").read_bytes()
    with observe(folder,out,fields) as (key,snap,read):
        def state(label):
            vals=read(*[k for k in WATCH+S19_WATCH+("qt_pairs",) if k in fields])
            print(label, vals, flush=True)
            require(not vals["qt_bad"],"invalid backing page")
            return vals

        def grade(i):
            vals=state(f"recipe-{i}")
            if option=="native":
                require(vals["studio_lv_applied"]==i and vals["studio_film_busy"], "native stock did not apply")
                native(vals)
                return
            if option in ("nomem","corrupt"):
                require(vals['studio_lv_status']==(3 if option=="nomem" else 4) and not vals["studio_lv_shown"],
                        "failed resource fallback")
                return
            require(vals["studio_lv_shown"]==i and vals["qt_stock"]==i and vals["qt_committed"]==vals["slv_out"]!=0,"stock display")
            if option=="slow":
                require(vals["qt_pairs"]>=240,"did not process double rows")
            fields["output"]=(vals["slv_out"]&~0x40000000,691200)
            actual=read("output")["output"].to_bytes(691200,"little")
            expected=ref(looks[(i-1)*769:i*769])*480
            require(actual==expected,'full UYVY image mismatch')
            fields["source"]=((vals["qt_source"]&~0x40000000)-64,1440+128)
            raw=read("source")["source"].to_bytes(1440+128,"little")
            require(raw[:64]==raw[-64:]==b"Z"*64 and raw[64:-64]==ref(bytes(range(256))+bytes(512)+b"\x80"),
                    "changed native image")

        def native(vals):
            require(not vals["slv_ready"] and not vals["studio_lv_shown"] and not vals["slv_out"],"display still attached")
            require(vals["qt_committed"]==vals["qt_display"]==vals["qt_source"]!=0, "native page not restored")
            if option=="native":
                require(not any(vals[k] for k in ("studio_lv_frames","qt_starts","qt_state")),"disabled filter ran")

        def idle(label,stock):
            a=state(label)
            time.sleep(.8)
            b=state(label+"-later")
            for sample in (a,b):
                require(sample["lv"] and not sample["studio_film_busy"] and not sample["gui_state"],"not at LV idle")
                require(sample["studio_film_record"] and sample["studio_film_verified"]==
                        (sample["studio_film_record"] | (stock<<16)), "confirmed film mismatch")
                if option!="always":
                    native(sample)
            require(b["qt_steps"]>a["qt_steps"],"observation captured a stalled task")
            if option=="always":
                require(b["studio_lv_frames"]>a["studio_lv_frames"],"continuous mode stopped")
                grade(stock)
            else:
                for k in ("studio_lv_frames","qt_starts","qt_state"):
                    require(a[k]==b[k],"idle still rendering "+k)

        key("l",2)
        start=state("before")
        require(start.get("zebra_draw")==0,"zebras off")
        if s19:
            require(start["studio_lv_color"]=={"native":0,"always":2}.get(option,1),"preview preference")
            native(start)
        key("spc",.03)
        # Open the film selector through the standard QEMU MPU.
        key("delete",1.2)
        quick=snap("quick")
        if quick[2160*75+60:2160*75+63] != bytes((213,182,0)):
            key("right",1.1)
        key("spc",.95)
        key("p",1.85)
        snap("preview")
        grade(1)
        if option in ("nomem","corrupt"):
            key("m",1.5)
            if s19:
                reverted=state("fallback-cancel")
                require(not reverted["studio_film_busy"] and not reverted["studio_film_verified"] and
                        not reverted["studio_lv_frames"],"failed resource recovery")
                native(reverted)
            return
        # Include the final monochrome stock on both stride paths.
        final=10 if option in ("regular","slow") else 2
        for i in range(2,final+1):
            key("bracket_right",1)
            grade(i)
        key("spc",1.6)
        if s19:
            idle("accepted",final)
            key("spc-bracket_right",1.65)
            grade(final%10+1)
            key("m",1.9)
            idle("cancelled",final)
            key("l",1.9)
            native(state("first-close"))
            key("l",2.2)
            idle("reopened",final)
        else:
            grade(10)
        key("l",1.9)
        end=state("closed")
        require(not end["slv_ready"] and not end["studio_lv_shown"] and not end["slv_out"],"unreleased display")
        require(end["qt_display"]==end["qt_source"],"original not restored")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--tree",default="s16",choices=run.studio_since("s16") + ("livetest",))
    parser.add_argument("--mode",default="regular",choices=("regular","nomem","corrupt","native","always","slow"))
    args=parser.parse_args()
    s19=args.tree in run.studio_since("s19")
    if not s19 and args.mode in ("native","always","slow"):
        parser.error("--mode native, always or slow requires --tree s19 or later")
    libs=run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio:"+os.environ.get("LD_LIBRARY_PATH",""),
                      SDL_AUDIODRIVER="dummy",QEMU_AUDIO_DRV="none")
    src=Path((WORK/(args.tree+".path")).read_text().strip()).resolve()
    require(src.parent==WORK and src.name.startswith(args.tree+"."),"unrecognized S16 tree")
    out=Path(tempfile.mkdtemp(prefix=args.tree+"-live-",dir=run.PROJECT/"private/emulation"))
    print(out,flush=True)
    with tempfile.TemporaryDirectory(prefix="qlive-",dir=WORK) as tmp:
        work=Path(tmp)
        tree=work/"tree"
        shutil.copytree(src,tree)
        payload,fields=build(tree,work,args.mode,s19)
        with virtual_body(payload) as folder:
            exercise(folder,out,fields,args.mode,s19)
    print("PASS live film",args.mode)

if __name__=="__main__":
    main()
