"""Exercise S15 on a private 700D test image. Never modifies the release.
The stand-in shutter sends one shot followed by one multi-file job. An
already existing image in the gap and late numbering are intentional.
Only the signal requesting a Canon-mode pause is synthetic, so the real
save/release/reload code must run for the test to pass.
"""
import os, time, tempfile, json, argparse
from pathlib import Path
import s15_auto as camera
from s15_auto import (WORK, STATE, PROGRESS, run, fixture, temporary_build,
    require, virtual_body, disk, observe, QuickBody, dashboard, pillow, reference)

BURST=r"""
    qtest_stage=3;
    for (int i=0;i<600 && studio_lab_progress<12 && studio_lab_state<3;i++) msleep(20);
    qtest_p0=studio_lab_progress;
    if (!qtest_p0 || qtest_p0>=99) {qtest_stage=40;return;}
    studio_lab_job(1);
    lab_shot_id=2; /* new stock for burst without changing frame one */
    msleep(220);
    for (int i=2;i<=5;i++)
    {
        if (i==3) continue; /* name already present on card */
        char a[60],b[60];
        snprintf(a,sizeof(a),"B:/DCIM/100CANON/TEST%d.JPG",i);
        snprintf(b,sizeof(b),"B:/DCIM/100CANON/IMG_%04d.JPG",i);
        if (lab_exists(b)) {qtest_stage=41;return;}
        FIO_RenameFile(a,b);
        if (!lab_exists(b) || lab_exists(a)) {qtest_stage=42;return;}
        if (i==2) {c->file_number=i;studio_lab_number(i,100);}
    }
    qtest_stage=4;
    qtest_pause=1;
    studio_lab_job(0);
    msleep(60);
    c->file_number=5; /* final-only notification across gap */
    studio_lab_number(5,100);
    for (int i=0;i<400 && !qtest_checkpoint && studio_lab_state<3;i++) msleep(25);
    msleep(480);
    qtest_p1=studio_lab_progress;
    qtest_pause=0;
    qtest_stage=5;
"""
def inject(tree):
    file=tree/"src/lab.inc"
    code=file.read_text()
    tag="    qtest_stage = 3;"
    assert code.count(tag)==1
    code=("volatile int qtest_pause,qtest_checkpoint,qtest_p0,qtest_p1;\n"+code.replace(tag,BURST))
    file.write_text(code.replace("if (!lab_viewing && !lv", "if (!qtest_pause && !lab_viewing && !lv"))
    file=tree/"src/pause.inc"
    code=file.read_text()
    file.write_text(code.replace("return lab_viewing || lab_shooting", "return qtest_pause || lab_viewing || lab_shooting")
        .replace("return !lab_shooting &&", "return qtest_pause || (!lab_shooting &&")
        .replace("!PLAY_MODE));","!PLAY_MODE)));")
        .replace("    lab_release(f);\n    if (!lab_sized", "    lab_release(f);\n    qtest_checkpoint++;\n    if (!lab_sized"))
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",type=Path,help="Full-size, uninterrupted S15 output from the same build")
    parser.add_argument("--viewer",action="store_true")
    parser.add_argument("--borrow-dma",action="store_true",help="Reject only pinned DMA pages")
    args=parser.parse_args()
    libs=run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",QEMU_AUDIO_DRV="none",SDL_AUDIODRIVER="dummy")
    out=Path(tempfile.mkdtemp(prefix='s15-queue-',dir=run.PROJECT/'private/emulation'))
    print(out,flush=True)
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        def fixture_build(tree):
            inject(tree)
            if args.borrow_dma:
                p=tree/"src/mem.c"
                code=p.read_text()
                tag="    if (flags & MEM_LAB_PIN)"
                require(code.count(tag)==1,"PIN branch")
                p.write_text(code.replace(tag,"    if (needs_dma && (flags & MEM_LAB_PIN)) return -1;\n"+tag))
        payload,fields=temporary_build(Path(tmp),False,None,fixture_build)
        with virtual_body(payload) as folder:
            album=folder/'DCIM/100CANON'
            album.mkdir(parents=True)
            first=fixture(864)
            small=fixture(120)
            old=b"untouched DCF sentinel"
            (album/"QTEST.JPG").write_bytes(first)
            (album/"IMG_0003.JPG").write_bytes(old)
            for i in (2,4,5): (album/f"TEST{i}.JPG").write_bytes(small)
            disk(folder,'mcopy','-so',album.parent,'::')
            with observe(folder,out,fields) as (key,snap,read):
                QuickBody(key,snap).quick("menu",0)
                key("spc",.95);key("spc",1.65);key("delete",1.6)
                require(dashboard(snap("home")), "standby")
                start=time.monotonic()
                prev=None
                captured=False
                while True:
                    info=read(*fields)
                    if info!=prev:
                        print(*[f"{k}={info[k]}" for k in (STATE,PROGRESS,"lab_head","lab_tail","lab_paused","qtest_stage","qtest_checkpoint","pview_total")],flush=True)
                        prev=info
                    if not captured and info["lab_tail"]>=4 and info["lab_head"]==1:
                        snap("waiting");captured=True
                    if info[STATE]>=3 or info["qtest_stage"]>5 or time.monotonic()-start>130: break
                    if info[STATE]==3 and info["pview_total"]>=4: break
                    time.sleep(.16)
                snap("finished")
                require(info["pview_total"]==4 and info["lab_tail"]==4 and info["qtest_checkpoint"]==1 and
                        info["qtest_p0"]>0 and info["qtest_p1"]>=info["qtest_p0"] and info[STATE]==3,
                        f"Queue/checkpoint failure: {info}")
                print("Before/paused",info["qtest_p0"],info["qtest_p1"],flush=True)
                if args.viewer:
                    key("p",2.6);snap("play")
                    print("PLAY",read("lab_viewing","pview_count"),flush=True)
                    key("left",1.5);snap("previous")
                    key("m",1.6);snap("exit")
            export=folder/"export";export.mkdir()
            disk(folder,"mcopy","-s","::DCIM",out)
            disk(folder,"mcopy","-s","::ML/FILM",export)
            album=out/"DCIM/100CANON"
            film=export/"FILM"
            back=film/"BACKUP/100CANON"
            if args.borrow_dma:
                logfile="S16.LOG" if os.environ.get("STUDIO_S15_RELEASE")=="s16" else "S15.LOG"
                lines=(film/logfile).read_text().splitlines()
                require(len(lines)==4 and all("pool=2 tries=0 reopen=0" in s for s in lines),
                        f"DMA-only recovery {lines}")
                (out/logfile).write_text("\n".join(lines)+"\n")
            require(not list((film/"OUT").iterdir()),"Stale output or checkpoint")
            require((album/"IMG_0003.JPG").read_bytes()==old and not (back/"IMG_0003.JPG").exists(),"Prior image changed")
            for i in (1,2,4,5):
                name=f"IMG_{i:04}.JPG"
                require((back/name).read_bytes()==(first if i==1 else small),"Fast image changed")
                result=(album/name).read_bytes()
                if i==1:
                    if args.baseline:require(result==args.baseline.read_bytes(),"Output differs from uninterrupted rendering")
                    camera.verify(first,result,864)
                else:
                    dims,colors=json.loads(pillow(small));shape,actual=json.loads(pillow(result))
                    err=sum(abs(a-b) for u,v in zip(reference(2,colors),actual) for a,b in zip(u,v))/72
                    require(dims==shape and err<4,f"Wrong queued stock {i}: {err}")
            print("PASS shot during development, new stock, late number, gap, queue, checkpoint and backups")
if __name__=="__main__": main()
