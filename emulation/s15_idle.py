"""Read-only S15 standby wake sample. Use the guest timer, not host wall time."""
import os
from pathlib import Path
import tempfile
import time
from s15_develop import layout, WORK, run, require, virtual_body, observe

release = run.BUILDS["s15"]
libs=run.HOME/"local/usr/lib/x86_64-linux-gnu"
os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",QEMU_AUDIO_DRV="none", SDL_AUDIODRIVER="dummy")
fields=layout(release)
from elftools.elf.elffile import ELFFile
elf=Path((WORK/"s15.path").read_text().strip())/"platform/700D.115/build/magiclantern"
with elf.open("rb") as f:
    sym=ELFFile(f).get_section_by_name(".symtab")
    for key in ("lab_wakes","tskmon_total_runtime","studio_cpu_epoch"):
        obj=sym.get_symbol_by_name(key)[0]
        fields[key]=(obj["st_value"],obj["st_size"])
out=Path(tempfile.mkdtemp(prefix="s15-idle-",dir=run.PROJECT/"private/emulation"))
print(out)
with virtual_body(release) as folder, observe(folder,out,fields) as (key,snap,read):
    time.sleep(2.0)
    a=read(*fields)
    time.sleep(12.0)
    b=read(*fields)
    require(a["studio_cpu_epoch"]==b["studio_cpu_epoch"],"timer reset")
    elapsed=((b["tskmon_total_runtime"]-a["tskmon_total_runtime"])&0xffffffff)/1e6
    delta=[((b["lab_wakes"]>>(32*i))-(a["lab_wakes"]>>(32*i)))&0xffffffff for i in range(3)]
    print("guest seconds",round(elapsed,2),"watch/work/view",delta,"wakes per second",sum(delta)/elapsed)
    require(elapsed>3 and sum(delta)/elapsed<6 and all(delta),"Unexpected idle polling or stopped task")
    print("PASS idle timeouts and wake counters")
