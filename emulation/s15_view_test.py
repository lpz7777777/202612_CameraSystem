#!/usr/bin/env python3
"""QEMU-only playback and preview-cache regression for Studio S15.

Use a disposable build and synthetic photos. The 700D MPU has no sensor
and provides no native YUV page, so the fixture supplies shot events and
one private, guarded display page. All image processing, publishing, file
reads, checksum checks, display swaps and input handling run on the guest.
The third cache open alone simulates a missing cache to exercise full decode.
"""
import json
import argparse
import os
from pathlib import Path
import tempfile
import time

import s15_auto as camera
from s15_auto import (WORK, STATE, QuickBody, dashboard, disk, fixture,
                      observe, require, run, virtual_body)

# The first simulated shutter is provided by s15_auto. Generate one more
# completed photo with a different recipe, then allocate the display. No
# screen or memory reservations survive outside the temporary emulator.
FRAGMENTED=False
SHOTS = r"""
    qtest_stage=3;
    while (pview_total<1 && studio_lab_state<4) msleep(100);
    if (!pview_total) {qtest_stage=31;return;}
    msleep(850);
    const char *src2="B:/DCIM/100CANON/QTEST2.JPG";
    const char *dst2="B:/DCIM/100CANON/IMG_0002.JPG";
    if (!lab_exists(src2) || lab_exists(dst2)) {qtest_stage=32;return;}
    studio_lab_job(1);
    lab_shot_id=2;
    FIO_RenameFile(src2,dst2);
    msleep(180);
    if (!lab_exists(dst2) || lab_exists(src2)) {qtest_stage=33;return;}
    c->file_number=2;
    studio_lab_number(2,100);
    studio_lab_job(0);
    qtest_stage=4;
    while (pview_total<2 && studio_lab_state<4)
    {
        v_native=PLAY_MODE;
        v_active=lab_viewing;
        msleep(30);
    }
    if (pview_total!=2) {qtest_stage=34;return;}
    while (lab_running || studio_lab_state!=3) msleep(40);
    void *screen=lab_alloc(QR_WORDS*4+128);
    if (!screen) {qtest_stage=35;return;}
    memset(UNCACHEABLE(screen),0x59,QR_WORDS*4+128);
    v_screen=(uintptr_t)screen+64;
    v_base=qr_digest(UNCACHEABLE(v_screen));
    qtest_stage=5;
    for (;;)
    {
        v_native=PLAY_MODE;
        v_active=lab_viewing;
        if (v_labels>=4 && !lab_viewing && !PLAY_MODE) v_lost=1;
        msleep(30);
    }
"""

VIEW = r"""
volatile unsigned v_screen,v_base,v_labels,v_native,v_active,v_swaps,v_trash,v_lost;
volatile unsigned v_start,v_render,v_begin_read,v_read_ms;
volatile unsigned v_read_cache,v_read_jpeg,v_missed,v_decoded;
static uintptr_t v_page(void)
{
    return v_lost ? 0 : (uintptr_t)v_screen;
}
"""

# All tests before the third cache read use the normal FIO path. Do not
# intercept file creation or the post-write verification pass.
FAULT = r"""
    extern volatile unsigned v_active,v_read_cache,v_read_jpeg,v_missed,v_decoded;
    if (v_active && !strncmp(new_filename,"B:/ML/FILM/PV/",14))
    {
        if (++v_read_cache==3) {++v_missed;return 0;}
    }
    if (v_active && !strncmp(new_filename,"B:/DCIM/",8)) ++v_read_jpeg;
"""


def edit(file, old, new):
    text=file.read_text()
    require(text.count(old)==1, f"{file.name} unexpected hook location {old}")
    file.write_text(text.replace(old,new))


def inject(tree):
    folder=tree/"src"
    edit(folder/"lab.inc", "    qtest_stage = 3;", SHOTS)
    fio=folder/"fio-ml.c"
    tag="    FILE* f = _FIO_OpenFile(new_filename, mode);"
    fault = FAULT
    if FRAGMENTED:
        # Corrupt only our third buffer in RAM after a normal cache read.
        fault=fault.replace("{++v_missed;return 0;}","++v_missed;")
        edit(folder/"mem.c","    int needs_dma = (flags & MEM_DMA) ? 1 : 0;", """
    extern volatile int qtest_stage;
    if (qtest_stage==5 && (flags & (MEM_LAB_PIN|MEM_LAB)) && size>72*1024) return -1;
    int needs_dma = (flags & MEM_DMA) ? 1 : 0;""")
    edit(fio,tag,fault+tag)
    play=folder/"play.inc"
    text=play.read_text().replace('#include "viewer.inc"',(folder/"viewer.inc").read_text())
    # Emulate the native YUV address and layout, not Canon's GUI mode.
    start=text.index("static int pview_page(")
    end=text.index("\n}",start)+2
    text=text[:start]+"""static int pview_page(uintptr_t page)
{
    return page && v_page()==page && PLAY_MODE && DISPLAY_STATEOBJ &&
        DISPLAY_IS_ON && !EXT_MONITOR_CONNECTED && !lv && !lens_info.job_state &&
        !lab_stopping();
}"""+text[end:]
    text=text.replace("qr_page()", "v_page()")
    text=text.replace("menu_request_image_backend()", "pview_page(page)")
    if FRAGMENTED:
        text=text.replace("if (frame->part[0]) return 1;", "if (optional) return 0; if (frame->part[0]) return 1;")
        text=text.replace("    ok=hash==item->preview;","    if (v_read_cache==3) hash^=1;\n    ok=hash==item->preview;")
    play.write_text(VIEW+text)
    edit(play, "    int key=event->param;", """    int key=event->param;
    if (key==BGMT_PLAY || key==BGMT_PRESS_LEFT || key==BGMT_PRESS_RIGHT) v_start=get_ms_clock();
    if (lab_viewing && key==BGMT_TRASH) ++v_trash;""")
    tag="    s->io.written+=n;"
    edit(play,tag,tag+"\n    v_decoded+=n;")
    edit(play,"        if (!pview_decode(&item,dest))","        v_begin_read=get_ms_clock();\n        if (!pview_decode(&item,dest))")
    # S15a has another position check at the repaint label.
    tag = "        if (pos!=pview_pos) continue;"
    body = play.read_text()
    require(tag in body and body.index(tag)>body.index("v_begin_read=get_ms_clock();"), "decode timing")
    play.write_text(body.replace(tag,"        v_read_ms=get_ms_clock()-v_begin_read;\n"+tag,1))
    for fn,step in (("pview_swap","++v_swaps;"),("pview_label","v_render=get_ms_clock()-v_start;++v_labels;")):
        text=play.read_text()
        start=text.index("\n{",text.index(" "+fn+"("))+2
        play.write_text(text[:start]+"\n    "+step+text[start:])


def add_fields(payload,fields):
    from elftools.elf.elffile import ELFFile
    names=("v_render","v_read_ms","v_screen","v_base","v_labels","v_native","v_active","v_swaps","v_lost",
           "v_trash","v_read_cache","v_read_jpeg","v_missed","v_decoded","pview_pos",
           "pview_hits","pview_fallbacks","pview_bmp")
    with (payload.parent/"magiclantern").open("rb") as binary:
        symbols=ELFFile(binary).get_section_by_name(".symtab")
        for name in names:
            entry=symbols.get_symbol_by_name(name)
            if entry:
                fields[name]=(entry[0]["st_value"],4)


def exercise(folder,out,fields):
    tracked=[n for n in fields if n.startswith(("pview_","v_")) or
             n in (STATE,camera.PROGRESS,"lab_viewing","qtest_stage","gui_state","lab_error")]
    with observe(folder,out,fields) as (key,snap,read):
        def wait(test,label,timeout=10):
            start=time.monotonic()
            while True:
                info=read(*tracked)
                if test(info):
                    print(label,info,flush=True)
                    snap(label)
                    return info
                if info["qtest_stage"]>5 or time.monotonic()-start>timeout:
                    snap("failure")
                    raise RuntimeError(f"{label} timed out {info}")
                time.sleep(.2)

        QuickBody(key,snap).quick("menu",0)
        key("spc",.95)
        key("spc",1.65)
        key("delete",1.7)
        require(dashboard(snap("home")), "standby")
        # With an earlier render available and the latest still in progress,
        # the native handler must see PLAY, not the previous ML frame.
        wait(lambda i:i["qtest_stage"]==4 and i[STATE]==2 and
             2<=i[camera.PROGRESS]<85 and i["pview_total"]==1,"pending",120)
        key("p",.75)
        busy=wait(lambda i:i["v_native"] and not i["lab_viewing"],"busy-canon")
        require(not busy["v_labels"] and not busy["v_swaps"],"Stale frame during LUT")
        key("p",.95)
        wait(lambda i:i["gui_state"]==0 and not i["lab_viewing"],"busy-close")
        ready=wait(lambda i:i["qtest_stage"]==5 and i[STATE]==3,"ready",160)
        fields["page"]=(ready["v_screen"]-64,720*480*2+128)
        def page():
            size=fields["page"][1]
            data=read("page")["page"].to_bytes(size,"little")
            require(data[:64]==data[-64:]==b"Y"*64, "Display guards")
            return data[64:-64]

        original=page()
        require(original==b"Y"*len(original),"Test screen unavailable")
        key("p",1.4)
        first=wait(lambda i:i["v_labels"]==1 and i["v_active"],"latest")
        require(first["pview_pos"]==0 and first["pview_count"]==2,"Newest frame")
        require(first["pview_hits"]==1 and first["pview_fallbacks"]==0,"First frame missed cache")
        newest=page()
        require(newest!=original,"Empty photo")
        key("delete",.55)
        same=read("v_trash","lab_viewing","pview_pos")
        require(same["v_trash"] and same["lab_viewing"] and not same["pview_pos"]
                and page()==newest,"Viewer failed to swallow erase")
        key("left",.65)
        second=wait(lambda i:i["v_labels"]==2 and i["pview_pos"]==1,"previous")
        require(second["pview_hits"]==2 and second["pview_fallbacks"]==0,"Previous frame missed cache")
        older=page()
        require(older not in (original,newest),"Previous photo")
        key("right",.65)
        third=wait(lambda i:i["v_labels"]==3 and i["pview_pos"]==0,"jpeg")
        require(third["pview_hits"]==2 and third["pview_fallbacks"]==1 and third["v_missed"]==1,
                "An absent preview must fall back to the published JPEG")
        jpeg=page()
        require(jpeg not in (original,older),"No JPEG fallback")
        key("m",1.3)
        closed=wait(lambda i:not i["lab_viewing"] and not i["v_native"] and
                    i["gui_state"]==0,"menu-close")
        require(page()==original and closed["v_swaps"]==(6 if FRAGMENTED else 4),"Original page restoration")
        key("p",1.4)
        fourth=wait(lambda i:i["v_labels"]==4 and i["v_active"],"reopen")
        require(page()==newest and fourth["pview_hits"]==3,
                "Latest frame changed on reopening")
        key("p",1.5)
        native=wait(lambda i:i["v_native"] and not i["lab_viewing"],"native")
        require(page()==original and native["v_swaps"]==(8 if FRAGMENTED else 6),"Failed to return to Canon")
        key("p",1.0)
        wait(lambda i:i["v_lost"] and i["gui_state"]==0,"no-page")
        key("p",1.1)
        missing=wait(lambda i:i["v_labels"]==5 and i["lab_viewing"],"fallback")
        require(page()==original and missing["v_swaps"]==(8 if FRAGMENTED else 6) and missing["pview_bmp"] and
                missing["pview_hits"]==4, "Bitmap fallback or invalid YUV guard")
        key("m",1.0)
        wait(lambda i:not i["lab_viewing"] and i["gui_state"]==0,"bmp-close")
    return [busy,first,second,third,fourth,native,missing],(newest,older,jpeg)


def verify(folder,out,shots,result):
    states,frames=result
    export=folder/"export"
    export.mkdir()
    disk(folder,"mcopy","-s","::DCIM",export)
    disk(folder,"mcopy","-s","::ML/FILM",export)
    album=export/"DCIM/100CANON"
    film=export/"FILM"
    for n,source in enumerate(shots,1):
        name=f"IMG_{n:04d}.JPG"
        require((film/"BACKUP/100CANON"/name).read_bytes()==source,"Original backup")
        data=(album/name).read_bytes()
        require(data!=source and data[-2:]==b"\xff\xd9","Published JPEG was modified")
    require(not list((film/"OUT").iterdir()),"Unexpected temporary output")
    def centre(frame):
        require(len(frame)==720*480*2,"Screen dimensions")
        result=bytearray()
        for y in range(480):
            row=frame[y*1440:(y+1)*1440]
            if 24<=y<456:
                require(row[:72]+row[-72:]==b"Y"*144,"Horizontal guards")
                result.extend(row[72:-72])
            else:
                require(row==b"Y"*1440,"Vertical guards")
        return bytes(result)

    latest,previous,jpeg=map(centre,frames)
    for slot,expected in enumerate((previous,latest)):
        data=(film/f"PV/PV{slot:02}.BIN").read_bytes()
        name=f"B:/DCIM/100CANON/IMG_{slot+1:04d}.JPG".encode()
        require(len(data)==560128 and data[:16]==b"STUDIO-PV14-YUV\0" and
                data[16:19]==bytes([slot,14,slot+1]) and data[32:62]==name+b"\0",
                "Cache header")
        require(data[256:]==expected,"Displayed region not byte-identical to preview")
    # Chroma is signed. Bias before subtraction to avoid wrap at neutral.
    delta=[abs((a^128)-(b^128)) if not i%2 else abs(a-b)
           for i,(a,b) in enumerate(zip(latest,jpeg))]
    mae=sum(delta)/len(delta)
    print(f"cache vs JPEG screen MAE {mae:.5f}, max {max(delta)}")
    require(mae<3,"Cached preview differs significantly from decoded JPEG")
    require(not states[1]["v_decoded"] and not states[2]["v_decoded"],
            "Unnecessary full JPEG read on a cache hit")
    require(states[3]["v_decoded"]==states[-1]["v_decoded"]==(album/"IMG_0002.JPG").stat().st_size,
            "Fallback did not read one complete JPEG")
    require(latest==jpeg,"Cache pixels differ from the full JPEG decoder")
    (out/"observations.json").write_text(json.dumps(states,indent=2)+"\n")


def main():
    global FRAGMENTED
    parser=argparse.ArgumentParser()
    parser.add_argument("--fragmented",action="store_true",help="Only 72 KiB blocks, one frame, bad third checksum")
    FRAGMENTED=parser.parse_args().fragmented
    libs=run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    out=Path(tempfile.mkdtemp(prefix="s15-view-",dir=run.PROJECT/"private/emulation"))
    print(out,flush=True)
    with tempfile.TemporaryDirectory(prefix="s15-view-",dir=WORK) as tmp:
        payload,fields=camera.temporary_build(Path(tmp),False,None,inject)
        add_fields(payload,fields)
        with virtual_body(payload) as folder:
            album=folder/"DCIM/100CANON"
            album.mkdir(parents=True)
            full=fixture(864)
            (album/"QTEST.JPG").write_bytes(full)
            (album/"QTEST2.JPG").write_bytes(full)
            disk(folder,"mcopy","-so",album.parent,"::")
            result=exercise(folder,out,fields)
            verify(folder,out,(full,full),result)
    print("PASS display, previous/next, erase, MENU, Canon playback, originals")


if __name__=="__main__":
    main()
