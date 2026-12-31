"""Exercise the actual A, C, E LCD pages on three temporary virtual cards.
Use STUDIO_S15_RELEASE=s22 under WSL. Only the default S10 target may
replace its 48 preview PNGs with --publish."""
import argparse
import os
from pathlib import Path
import shutil
import tempfile
import run
from s4_reboot import boot, virtual_body
from s8_detect import dashboard
from studio_check import require

def check(theme, screens, version="s10"):
    with tempfile.TemporaryDirectory(prefix=version+"-art-", dir=run.HOME) as tmp:
        build = Path(tmp) / "card"
        shutil.copytree(run.BUILDS[version],build)
        prefs = build/"ML/SETTINGS/MAGIC.CFG"
        prefs.parent.mkdir(exist_ok=True)
        prefs.write_bytes(f"studio.dash.theme = {1+'ACE'.index(theme)}\r\n".encode())
        with virtual_body(build) as folder, boot(folder, screens, theme) as (key,snap,_):
            home = snap("home")
            require(dashboard(home)==theme, "wrong theme "+theme)
            # Include the horizontal rule and exclude the tiny activity dot at bottom right.
            end = {"A":54,"C":53,"E":50}[theme] * 2160
            def page(k, label, delay=.62):
                key(k,delay)
                frame=snap(label)
                require(frame[:end] == home[:end], f"{theme} {label} header mismatch")
                return frame
            q = page("q","q",1.05)
            lower=slice(260*2160,430*2160)
            require(home[lower]!=q[lower],"Q didn't open")
            iso = page("bracket_right","iso")
            require(iso[lower]!=q[lower],"dial didn't select ISO")
            require(page("m","cancel")[lower]==q[lower],"MENU did not cancel")
            row=[q[lower]]
            for i,k in enumerate(("right","right","down","left","left")):
                row.append(page(k,"cell-"+str(i))[lower])
            require(len(set(row))==6,"grid navigation")
            require(dashboard(page("q","exit",1))==theme,"Q exit")
            direct=[]
            for name,k in (("wb","up"),("drive","left"),("style","down"),("af","right")):
                original=page(k,name,1.0)
                direct.append(original[lower])
                require(original[end:255*2160]==q[end:255*2160],name+" summary shift")
                if name!="af":
                    nextval=page("bracket_right",name+"-dial")
                    require(nextval[lower]!=original[lower],name+" unchanged")
                    require(original[:255*2160]==nextval[:255*2160],name+" dial moved header")
                restored=page("m",name+"-back",1.0)
                require(dashboard(restored)==theme and restored[:405*2160]==home[:405*2160],
                        name+" cancelled but shot settings changed")
            require(len(set(direct))==4,"direct popups")
            page("q","back-q",1.0)
            page("spc","edit")
            key("shift",1.1)
            require(dashboard(snap("half"))==theme, "half-press exit")
            print(f"PASS {theme} grid, dial, 4 directions, fixed top rows, MENU, Q and half-press",flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--themes",default="ACE")
    p.add_argument("--publish",action="store_true")
    args=p.parse_args()
    version=os.environ.get("STUDIO_S15_RELEASE","s10")
    require(version in run.studio_since("s10"),"Requires S10 or later")
    if args.publish and version!="s10":
        p.error("The --publish option updates S10 examples and requires S10")
    libs=run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",
                      QEMU_AUDIO_DRV="none",SDL_AUDIODRIVER="dummy")
    out=Path(tempfile.mkdtemp(prefix=version+"-panels-",dir=run.PROJECT/"private/emulation"))
    print(out,flush=True)
    for theme in args.themes:
        check(theme,out,version)
    if args.publish:
        target=run.PROJECT/"previews/s10/screens"
        target.mkdir(exist_ok=True,parents=True)
        for theme in args.themes:
            for label in ("home","q","iso","wb","style","drive","af","wb-dial","style-dial","drive-dial","edit",*(f"cell-{i}" for i in range(5))):
                shutil.copyfile(out/f"{theme}-{label}.png",target/f"{theme}-{label}.png")

if __name__=="__main__":
    main()
