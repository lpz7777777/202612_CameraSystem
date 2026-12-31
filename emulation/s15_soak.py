"""Two 20-photo bursts on a private FAT volume. Check queue and viewer wrap.

The 288x192 frames shorten this test. No hardware capture or SD access.
"""
import os
from pathlib import Path
import tempfile
import time

import s15_auto as camera
from s15_auto import WORK, STATE, QuickBody, dashboard, disk, fixture, observe, require, run, virtual_body

BURST = """
    for (unsigned group=0;group<2;group++)
    {
        /* Both groups fit the lookahead and queue. */
        msleep(1300);
        studio_lab_job(1);
        for (int i=1+group*20;i<=20+group*20;i++)
        {
            char from[64],to[64];
            snprintf(from,sizeof(from),"B:/DCIM/100CANON/TST_%04d.TMP",i);
            snprintf(to,sizeof(to),"B:/DCIM/100CANON/IMG_%04d.JPG",i);
            if (lab_exists(to)) {qtest_stage=90;return;}
            FIO_RenameFile(from,to);
            if (!lab_exists(to)) {qtest_stage=91;return;}
            c->file_number=i;
            studio_lab_number(i,100);
        }
        studio_lab_job(0);
        qtest_stage=2+group;
        while (pview_total<(group+1)*20 && studio_lab_state<4) msleep(100);
        while (lab_running) msleep(100);
    }
    qtest_stage=5;
"""


def inject(tree):
    p=tree/"src/lab.inc"
    s=p.read_text()
    start=s.index("    msleep(1100); /* real watcher")
    end=s.index("\n}",start)
    p.write_text(s[:start]+BURST+s[end:])


def main():
    libs=run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",QEMU_AUDIO_DRV="none",SDL_AUDIODRIVER="dummy")
    out=Path(tempfile.mkdtemp(prefix="s15-soak-",dir=run.PROJECT/"private/emulation"))
    print(out,flush=True)
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        payload,fields=camera.temporary_build(Path(tmp),False,None,inject)
        with virtual_body(payload) as folder:
            album=folder/"DCIM/100CANON"
            album.mkdir(parents=True)
            data=fixture(48)
            (album/"QTEST.JPG").write_bytes(data)
            for i in range(1,41):
                (album/f"TST_{i:04d}.TMP").write_bytes(data)
            disk(folder,"mcopy","-so",album.parent,"::")
            with observe(folder,out,fields) as (key,snap,read):
                QuickBody(key,snap).quick("menu",0)
                key("spc",.95)
                key("spc",1.65)
                key("delete",1.5)
                require(dashboard(snap("home")),"dashboard")
                start=time.monotonic()
                previous=-1
                while True:
                    info=read(STATE,"lab_head","lab_tail","pview_total","qtest_stage","lab_error")
                    if info["pview_total"]!=previous:
                        previous=info["pview_total"]
                        print(info,flush=True)
                    if info["qtest_stage"]>=5 or info[STATE]>=4 or time.monotonic()-start>180:break
                    time.sleep(.3)
                require(info["qtest_stage"]==5 and info["lab_tail"]==40 and info["lab_head"]==40 and
                        info["pview_total"]==40 and info[STATE]==3,str(info))
                key("p",1.6)
                snap("latest")
                require(read("pview_count")["pview_count"]==32,"Viewer ring did not wrap")
                key("right",1.0)
                snap("oldest")
                key("m",1.0)
                require(not read("lab_viewing")["lab_viewing"],"Cannot close review")
            export=folder/"export"
            export.mkdir()
            disk(folder,"mcopy","-s","::DCIM",export)
            disk(folder,"mcopy","-s","::ML/FILM",export)
            film=export/"FILM"
            lines=(film/"S15.LOG").read_text().splitlines()
            (out/"S15.LOG").write_text("\n".join(lines)+"\n")
            require(len(lines)==40 and all(" E00 " in x for x in lines),"Missing result")
            hits=sum(" reuse=3 " in x for x in lines)
            require(hits==38, f"Expected 38 paired reuse hits, found {hits}")
            require(not list((film/"OUT").iterdir()),"leftover temp")
            outputs=set()
            for i in range(1,41):
                name=f"100CANON/IMG_{i:04d}.JPG"
                require((film/"BACKUP"/name).read_bytes()==data,name)
                outputs.add((export/"DCIM"/name).read_bytes())
            require(len(outputs)==1 and data not in outputs,"Divergent outputs")
            camera.verify(data,outputs.pop(),48)
            print("PASS 40 JPEGs, identical results, 40 originals, 38 reuse hits, 32-frame viewer ring")


if __name__=="__main__":
    main()
