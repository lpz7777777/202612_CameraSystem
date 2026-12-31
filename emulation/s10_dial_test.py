"""Check catch-up/cancel after a burst of dial events on a virtual 700D in Av."""
from s10_write_test import WATCH, parameter_release, observe, virtual_body, run, dashboard, require
from s10_write_test import trace_fields, trace_params
from pathlib import Path
import argparse
import os, tempfile, time
from unittest.mock import patch

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", action="store_true", help="Check the S22 event ring for stray submits")
    trace = parser.parse_args().trace
    libs = run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    version, build, fields = parameter_release()
    if trace: trace_fields(version, fields)
    out = Path(tempfile.mkdtemp(prefix=version+"-dial-",dir=run.PROJECT/"private/emulation"))
    print(out,flush=True)
    with virtual_body(build) as folder, observe(folder,out,fields) as (key,snap,read):
        key("9",5.7)
        base=read(*WATCH)
        require(base["shooting_mode"]==2 and dashboard(snap("av"))=="A","Av")
        if trace: cursor = read("rt_next")["rt_next"]
        key("q",.8)
        grid=snap("grid")
        for direction in ("left","right"):
            # The normal run.press holds a key for 100 ms. Do not overlap
            # virtual key holds: QEMU serializes unfinished monitor events.
            def tick(proc,k,delay):
                run.send(proc,"sendkey "+k+" 20")
                time.sleep(delay)
            with patch.object(run,"press",tick):
                for i in range(16):
                    key("bracket_"+direction,.10)
            time.sleep(.90)
            peak=snap("burst-"+direction)
            require(peak[:54*2160]==grid[:54*2160] and peak[260*2160:420*2160]!=grid[260*2160:420*2160],"No picker")
            if direction=="left": low=peak
            else: require(peak[:420*2160]!=low[:420*2160],"Didn't reverse")
            require(read(*WATCH)==base,"Dial wrote before SET")
            if trace: cursor = trace_params(read, cursor, direction)
        key("m",.8)
        require(snap("cancel")[:440*2160]==grid[:440*2160],"Grid cancel")
        key("q",.9)
        for action in ("up","left","down","right"):
            key(action,.66)
            key("bracket_right",.18)
            key("m",.88)
            require(dashboard(snap("back-"+action))=="A","Did not exit "+action)
            require(read(*WATCH)==base,"Direct cancel changed settings")
            if trace: cursor = trace_params(read, cursor, action)
        if trace:
            trace_params(read, cursor, "cancel")
            print("PASS no REQ or DONE on dial/cancel")
        print("PASS Av 32 dial events, grid cancel and four direct returns, no property changes")

if __name__=="__main__":
    main()
