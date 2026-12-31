# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline ARM instructions, includes conditional issue slots. Not elapsed camera time."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import random
from subprocess import check_call
from unicorn import UC_HOOK_BLOCK
ROOT=Path(__file__).resolve().parent
PREV=ROOT.parent.parent/"s11/color"
sys.path.insert(0,str(PREV))
from check import Arm, STOCK, chart

def measure(temp, source, flags):
    os.environ["TMPDIR"] = str(temp)
    elf, blob = temp/"test.elf", temp/"test.bin"
    check_call(["arm-none-eabi-gcc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                "-ffreestanding", "-I", PREV, "-I",ROOT.parent.parent/"s12/color", *flags, "-mcpu=arm946e-s", "-marm", "-nostdlib",
                "-Wl,-Ttext=0x10000", "-Wl,-e,film_workspace", ROOT/source,
                "-o", elf, "-lgcc"])
    check_call(["arm-none-eabi-objcopy", "-O", "binary", elf, blob])
    arm = Arm(elf,blob)
    w,h = 5184,3456
    n = arm.call("workspace",w,h)
    stock = int(os.getenv("FILM","6"))
    data = STOCK[stock]
    work, asset, io = 0x100014,0x40000,0x300014
    arm.cpu.mem_write(asset,data)
    assert arm.call("init",work,n,asset,len(data),stock,w,h) == 1
    scenario=os.environ.get("SCENE","patches")
    rng=random.Random(700)
    if scenario=="noise":
        rows=[rng.randbytes(3*w) for _ in range(4)]
    elif scenario=="neon":
        rows=[bytes(rng.randrange(180,256) for _ in range(w*3)) for _ in range(4)]
    elif scenario=="tones":
        rows=[bytes(x//28+rng.randrange(16,48)+k*5 for x in range(w) for k in range(3))
              for _ in range(4)]
    else:
        rows = [chart(w,1),b'\x20\x20\x20'*w,b'\xff\xff\xff'*w,b'\x60\x60\x60'*w]
    for i in range(109):
        arm.cpu.mem_write(io,rows[i%4])
        assert arm.call("row",work,io,io) in [0,1]
    stats = [0,0]
    def count(cpu, addr, size, _):
        stats[0] += size//4
        stats[1] += 1
    arm.cpu.hook_add(UC_HOOK_BLOCK,count)
    arm.cpu.ctl_remove_cache(0x10000,0x20000)
    for i in range(109,117):
        arm.cpu.mem_write(io,rows[i%4])
        assert arm.call("row",work,io,io) == 1
    per = stats[0]/(8*w)
    assert per > 100
    print(scenario, source, flags, f"{per:.2f} ARM instructions/pixel, {stats[1]/(8*w):.2f} blocks/pixel, "
          f"{per*w*h/1e9:.3f}G instructions at {w}x{h}")

    return per

if __name__=="__main__":
    with TemporaryDirectory(dir="/tmp") as folder:
        flags=sys.argv[1:] or ["-O2"]
        for scene in ["patches","noise","neon","tones"]:
            os.environ["SCENE"]=scene
            old=measure(Path(folder),"../../s12/color/color.c",flags)
            new=measure(Path(folder),"color.c",flags)
            print(f"change {(new/old-1)*100:.1f}%")
            assert new < old
