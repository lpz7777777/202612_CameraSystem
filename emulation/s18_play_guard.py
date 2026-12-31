#!/usr/bin/env python3
"""QEMU only. Press PLAY while automatic publication checks its source.

Use a disposable 700D build and one synthetic JPEG in an initially empty
DCF index. The only addition in the worker is a delay and two counters.
"""
import os
from pathlib import Path
import tempfile
import time

import s15_auto as q


def inject(tree):
    f = tree / "src/lab.inc"
    s = f.read_text()
    head = "static int lab_same_photo(struct lab_request *j)\n{"
    q.require(s.count(head) == 1, "Unknown publication check")
    s = "volatile unsigned qtest_checkpoint, qtest_pause;\n" + s.replace(head, head + """
    if (++qtest_checkpoint==1)
    {
        /* Widen one window for a real emulated PLAY event. */
        for (int i=0;i<200 && !PLAY_MODE;i++) msleep(50);
        if (PLAY_MODE) qtest_pause=1;
    }""")
    # Observe entry into the existing wait, without replacing the predicate.
    anchor = "        rt_wait_worker(commit,token);"
    q.require(s.count(anchor) == 1, "Unknown publication wait")
    f.write_text(s.replace(anchor, "        if (commit && PLAY_MODE && qtest_pause) qtest_pause=2;\n"+anchor))


def main():
    os.environ["STUDIO_S15_RELEASE"]="s18"
    libs = q.run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    data = q.fixture(120)
    with tempfile.TemporaryDirectory(dir=q.WORK, prefix="play-guard-") as tmp:
        out = Path(tmp)
        payload, fields = q.temporary_build(out, False, None, inject)
        with q.virtual_body(payload) as folder:
            album = folder/"DCIM/100CANON"
            album.mkdir(parents=True)
            (album/"QTEST.JPG").write_bytes(data)
            q.disk(folder,"mcopy","-so",album.parent,"::")
            with q.observe(folder,out,fields) as (key,snap,read):
                q.QuickBody(key,snap).quick("menu",0)
                key("spc",.95)
                key("spc",1.65)
                key("delete",1.25)
                def wait_for(test, label, timeout=22):
                    end = time.monotonic()+timeout
                    while time.monotonic()<end:
                        st = read(q.STATE,q.PROGRESS,"gui_state","lab_error","qtest_checkpoint","qtest_pause")
                        if test(st):
                            print(label, st, flush=True)
                            return
                        time.sleep(.12)
                    raise AssertionError((label,st))
                wait_for(lambda s:s["qtest_checkpoint"]==1, "Before PLAY")
                key("p",1.4)
                wait_for(lambda s:s["gui_state"]==1 and s["qtest_pause"]==2 and
                         s["qtest_checkpoint"]==1 and s[q.STATE]==2, "Commit parked in Canon")
                time.sleep(1.2)
                q.require(read(q.STATE)[q.STATE]==2, "Committed in playback")
                key("p",1.4)
                wait_for(lambda s:s["gui_state"]==0 and s["qtest_checkpoint"]==2 and
                         s[q.STATE]==3 and s[q.PROGRESS]==100, "Rechecked on exit")
            q.disk(folder,"mcopy","-s","::DCIM",out)
            q.disk(folder,"mcopy","-s","::ML/FILM",folder)
            film = folder/"FILM"
            q.verify(data, (out/"DCIM/100CANON"/q.SHOT).read_bytes(), 120)
            q.require((film/"BACKUP/100CANON"/q.SHOT).read_bytes()==data, "Backup mismatch")
            q.require(not any((film/"OUT").iterdir()) and not list((film/"PV").glob("*.BIN")),"Residue")
            print((film/"S18.LOG").read_text())
            print("PASS PLAY during publication, one retry, correct JPEG and backup")


if __name__=="__main__":
    main()
