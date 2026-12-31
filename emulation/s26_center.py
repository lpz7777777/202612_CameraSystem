#!/usr/bin/env python3
"""S26 darkroom test with a private 700D.115 build and a disposable FAT image.

WSL: source ~/ml700d-work/env.sh
     python3 -Bu emulation/s26_center.py

Inject three capture notifications, extra scheduling time during shot 1 and
a reversible low-space decision on shot 2. The menu, queue, receipt handling
and publication are the actual firmware. No physical camera or SD involved.
"""
import hashlib
import os
from pathlib import Path
import re
import tempfile
import time
import s15_auto as q
from s9_menu_test import QuickBody, selected
from s23_art_jobs import glyphs, value
from s23_art import replace
from studio_check import require


def hook(tree):
    f = tree/"src/lab.inc"
    replace(f,"    c->file_number = 1;",'''    FIO_RenameFile("B:/DCIM/100CANON/NEXT.JPG","B:/DCIM/100CANON/IMG_0002.JPG");
    FIO_RenameFile("B:/DCIM/100CANON/LAST.JPG","B:/DCIM/100CANON/IMG_0003.JPG");
    c->file_number = 3;
    for (unsigned ix=1;ix<=3;ix++) studio_lab_number(ix,100);''')
    replace(f,"    lab_stage=71;","""    lab_stage=71;
    if (!j->restart && j->path[24]=='2') return 7;""")
    replace(f,"        int pct=(int)(row*99/h);","""        if (j->path[24]=='1') msleep(10);
        int pct=(int)(row*99/h);""")


def read_symbols(build,fields):
    from elftools.elf.elffile import ELFFile
    with (build.parent/"magiclantern").open("rb") as binary:
        syms=ELFFile(binary).get_section_by_name(".symtab")
        for name in ("job_user_pause","job_answer","job_request","job_current",
                     "lab_active_number","q_review","q_skipped","recent_total",
                     "lab_running","submenu_level","studio_direct_quick","studio_menu_opening"):
            s=syms.get_symbol_by_name(name)
            if s:
                fields[name]=(s[0]["st_value"],4)


def exercise(folder,build,out,fields):
    font=glyphs(build)
    with q.observe(folder,out,fields) as (key,snap,read):
        body=QuickBody(key,snap)
        def screen(label,row):
            pic=snap(label)
            state=read(*fields)
            print(label,state,flush=True)
            require(selected(pic)==row, f"{label} expected selected row {row}")
            return pic
        def until(desc,test,limit=30):
            start=time.monotonic()
            while True:
                status=read(*fields)
                if test(status):
                    print(desc,status,flush=True)
                    return status
                if time.monotonic()-start>=limit:
                    snap("timeout-"+desc)
                    raise AssertionError(f"{desc} timeout: {status}")
                time.sleep(.3)
        body.quick("start",0)
        key("spc",1.25)
        key("spc",1.65)
        key("delete",1.6)
        until("started",lambda s:s[q.STATE]==2 and s[q.PROGRESS]>=1 and s["lab_tail"]==3)
        body.quick("enter",1)
        key("spc",1.6)
        a=screen("opened",0)
        time.sleep(1.7)
        b=screen("refreshed",0)
        for pic in (a,b):
            status=value(pic,0,font)
            print("active",status,flush=True)
            require(re.fullmatch(r"#0001  F01  LUT [1-9][0-9]?%",status), "Active photo label")
            require(value(pic,3,font)=="1/2  #0002  F01", "Waiting queue label")
        require(value(a,0,font)!=value(b,0,font), "No progress refresh without input")
        key("down",.4);key("down",.5)
        key("bracket_right",.6)
        require(not read("job_user_pause")["job_user_pause"], "Wheel must never pause")
        key("spc",.75)
        paused=until("paused",lambda s:s["job_user_pause"] and s["lab_paused"])
        screen("paused",2)
        key("down",.5)
        key("bracket_right",.65)
        pic=screen("second",3)
        require(value(pic,3,font)=="2/2  #0003  F01", "Select third capture")
        key("down",.5)
        key("spc",.5)
        screen("armed",4)
        require(read("lab_head")["lab_head"]==1,"First SET must not cancel")
        key("up",.43);key("down",.45)
        key("spc",.65)
        require(read("lab_head")["lab_head"]==1,"Navigating away must disarm")
        time.sleep(3.15)
        key("spc",.55)
        require(read("lab_head")["lab_head"]==1,"Expired confirmation must disarm")
        key("spc",.6)
        cancelled=until("cancelled",lambda s:s["job_answer"]==1 and s["lab_head"]==2)
        require(cancelled[q.PROGRESS]==paused[q.PROGRESS],"Worker advanced while paused")
        require(value(screen("cancelled",4),3,font)=="1/1  #0002  F01","Wrong queue after cancel")
        key("up",.45);key("up",.5)
        key("spc",.75)
        until("resumed",lambda s:s[q.PROGRESS]>paused[q.PROGRESS] and not s["job_user_pause"])
        screen("resumed",2)
        until("one-published",lambda s:s["recent_total"]==2 and s["lab_error"]==71 and s["q_review"]==1,130)
        time.sleep(1)
        screen("failed",2)
        for _ in range(4):key("down",.44)
        key("spc",.55)
        require(read("lab_tail")["lab_tail"]==3,"First SET must not retry")
        screen("retry-armed",6)
        key("spc",.6)
        until("retried",lambda s:s["recent_total"]==3 and not s["q_review"] and s[q.STATE]==3)
        time.sleep(1)
        done=screen("done",6)
        require(value(done,0,font)=="--" and value(done,3,font)=="--", "Queue not empty")
        require(re.fullmatch(r"#0002  F01  JPG  [0-9]+s",value(done,5,font)), "Recent output")
        key("q",.9)
        screen("back",1)


def run_center():
    libs=q.run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(STUDIO_S15_RELEASE="s26",LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",
                      QEMU_AUDIO_DRV="none",SDL_AUDIODRIVER="dummy")
    out=Path(tempfile.mkdtemp(prefix="s26-center-",dir=q.run.PROJECT/"private/emulation"))
    src=Path((q.WORK/"s26.path").read_text().strip())
    print(out,src,hashlib.sha256((src/"platform/700D.115/build/autoexec.bin").read_bytes()).hexdigest(),flush=True)
    with tempfile.TemporaryDirectory(prefix="center-",dir=q.WORK) as tmp:
        payload,fields=q.temporary_build(Path(tmp),False,None,hook)
        read_symbols(payload,fields)
        with q.virtual_body(payload) as folder:
            first,other=q.fixture(864),q.fixture(120)
            album=folder/"DCIM/100CANON"
            album.mkdir(parents=True)
            for name,data in zip(("QTEST","NEXT","LAST"),(first,other,other)):
                (album/f"{name}.JPG").write_bytes(data)
            q.disk(folder,"mcopy","-so",album.parent,"::")
            exercise(folder,payload,out,fields)
            q.disk(folder,"mcopy","-s","::DCIM",out)
            q.disk(folder,"mcopy","-s","::ML/FILM",folder)
            film=folder/"FILM"
            dcim=out/"DCIM/100CANON"
            backup=film/"BACKUP/100CANON"
            require(not list(film.glob("*.PND")) and not list(film.glob("*.JOK")), "Stale records")
            require((dcim/"IMG_0003.JPG").read_bytes()==other and not (backup/"IMG_0003.JPG").exists(),"Cancellation changed photo")
            for data,n,side in ((first,1,864),(other,2,120)):
                name=f"IMG_{n:04d}.JPG"
                require((backup/name).read_bytes()==data, "Backup mismatch")
                q.verify(data,(dcim/name).read_bytes(),side)
            log=(film/"S26.LOG").read_text()
            (out/"S26.LOG").write_text(log)
            lines=log.splitlines()
            require(len(lines)==3 and all(token in row for row,token in zip(lines,
                    ("IMG_0001.JPG film=01 E00","IMG_0002.JPG film=01 E71","IMG_0002.JPG film=01 E00"))),
                    f"Missing/duplicate log or wrong completion: {log}")
    print("PASS center LCD refresh, pause, dial, per-shot cancel, E71 retry and publication with center continuously open")


if __name__=="__main__":
    run_center()
