#!/usr/bin/env python3
"""Test the shipping 700D menu, choice persistence and default on virtual SD."""
import os
import tempfile
from pathlib import Path
import run
from s4_reboot import virtual_body,boot,read_preferences
from s9_menu_test import QuickBody,value,selected
from studio_check import require


def main():
    libs=run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",QEMU_AUDIO_DRV="none",
                      SDL_AUDIODRIVER="dummy")
    version=os.environ.get("STUDIO_S15_RELEASE","s19")
    require(version in run.studio_since("s19"), "Unsupported build")
    out=Path(tempfile.mkdtemp(prefix=version+"-menu-",dir=run.PROJECT/"private/emulation"))
    print(out,flush=True)
    with virtual_body(run.BUILDS[version]) as folder:
        previous=None
        samples=set()
        for before,after in [(1,2),(2,0),(0,1)]:
            with boot(folder,out,str(before)) as (key,snap,_):
                body=QuickBody(key,snap)
                old=body.prefs("open",3)
                if previous is not None:
                    require(previous==value(old,3),"Menu after restart")
                key("spc",.65)
                snap("edit")
                key("bracket_right",.65)
                snap("change")
                key("spc",.85)
                end=snap("confirm")
                require(selected(end)==3 and value(end,3)!=value(old,3),"Mode not changed")
                previous=value(end,3)
                samples.add(previous)
                body.close("done","A")
            config=read_preferences(folder)
            print("saved",before,"->",after,config,flush=True)
            require(config.get("studio.film.color","1")==str(after),"Persistence failure")
        require(len(samples)==3,"Missing option")
    print("PASS S19 LV choices, in-menu confirmations and persistence across power cycles")


if __name__=="__main__":
    main()
