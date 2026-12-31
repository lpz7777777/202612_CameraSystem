"""Inspect bitmap swaps AND physical display state on a disposable QEMU 700D.
Read the same display state as DISPLAY_IS_ON, on both sides of screendump.
Never suppress a foreign bitmap while the display is on. Retain all evidence.
"""
from pathlib import Path
import json
import os
import sys
import tempfile
import time
from unittest.mock import patch
import run
from film_transition import scan_role, screen
from s8_detect import dashboard
from studio_check import require

def lcd_address(proc, work):
    # From the 700D.115 port's consts.h DISPLAY_STATEOBJ and
    # src/state-object.h current_state, only for this virtual machine.
    run.send(proc, "pmemsave 0x23d2c 4 display.ptr")
    run.frame(proc, work)
    addr = int.from_bytes((work/"display.ptr").read_bytes(),"little")
    require(0 < addr < 0x10000000 and not (addr & 3), "Invalid display object")
    return addr+0x1c

def record_lcd(proc,work,key,addr):
    first=run.frame(proc,work)
    images=[first]
    samples=[]
    before,after=work/"before.bin",work/"after.bin"
    start=time.monotonic()
    run.send(proc,f"sendkey {key} 100")
    while True:
        for f in (before,after,work/"screen.ppm"):
            f.unlink(missing_ok=True)
        run.send(proc,f"pmemsave 0x{addr:x} 4 before.bin\nscreendump screen.ppm\npmemsave 0x{addr:x} 4 after.bin")
        for _ in range(750):
            time.sleep(.003)
            if after.exists() and after.stat().st_size==4: break
        on=tuple(int.from_bytes(f.read_bytes(),"little") for f in (before,after))
        frame=(work/"screen.ppm").read_bytes().split(b"\n",3)[3]
        require(len(frame)==2160*480,"Bad screen")
        if frame!=images[-1]:images.append(frame)
        elapsed=round(1000*(time.monotonic()-start),2)
        samples.append((elapsed,len(images)-1,*on))
        if elapsed>850: return images,samples

def test(proc,work,build):
    out=Path(tempfile.mkdtemp(prefix=build+'-transitions-',dir=run.PROJECT/'private/emulation'))
    print(out,flush=True)
    time.sleep(2.3)
    ref=run.frame(proc,work)
    require(dashboard(ref)=="A","Expected A")
    addr=lcd_address(proc,work)
    errors=[]
    count=off=edges=standby=0
    fields=slice(0,2160*464)
    report=[]
    for n,k in enumerate(("q","right","spc","bracket_right","m","q","up","m","down","m","left","m","right","m")):
        images,samples=record_lcd(proc,work,k,addr)
        count+=len(samples)
        first,last=images[0][fields],images[-1][fields]
        require(first!=last,f"{n} {k} unchanged")
        classes=[scan_role(x[fields],first,last) for x in images]
        require(all(samples[-1][2:]),"display stayed off")
        suspicious=[]
        reached=False
        for ms,i,a,b in samples:
            c=classes[i]
            if not (a or b): off+=1
            elif not (a and b): edges+=1
            if c=="other" or (reached and c=="source") or images[i][:2160*54]!=ref[:2160*54]:
                filename=f"{n}-{k}-{i}.png"
                if a or b: errors.append(filename)
                else: standby+=1
                suspicious.append((ms,i,a,b,screen(images[i])))
            if c=="target":reached=True
        for i,image in enumerate(images):run.save_png(image,out/f"{n}-{k}-{i}.png")
        print(n,k,len(samples),classes,suspicious,flush=True)
        report.append(dict(key=k,samples=samples,states=classes,unexpected=suspicious))
    (out/'trace.json').write_text(json.dumps(dict(tests=report,count=count,off=off,edges=edges,
        hidden=standby,errors=errors),indent=1))
    require(dashboard(images[-1])=="A","Expected return to A")
    require(not errors,str(errors))
    print("PASS",count,"samples,",off,"LCD off,",edges,"state edges,",standby,
          "foreign samples exclusively while off, no visible third page or unstable header",flush=True)
    return 0

if __name__=='__main__':
    version=os.environ.get("STUDIO_S15_RELEASE","s10")
    require(version in run.studio_since("s10"),"Requires S10 or later")
    with patch.object(sys,'argv',['run.py','--test','--build',version]),patch.object(run,'capture',test):
        sys.exit(run.main())
