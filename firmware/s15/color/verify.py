# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare S15 against S14. Optional read-only test photo. No card I/O."""
from pathlib import Path
import os
import sys
import random
from subprocess import check_call, check_output
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent.parent/"s12/color"
S11=ROOT.parent.parent/"s11/color"
sys.path.insert(0,str(BASE))
sys.dont_write_bytecode=True
from verify import Arm, Native, IDS, native_resume, arm_resume, chart


def test(temp):
    os.environ["TMPDIR"]=str(temp)
    lib,prev,elf,blob=(temp/name for name in ("new.so","old.so","test.elf","test.bin"))
    opts=["-std=c11","-Wall","-Wextra","-Werror","-ffreestanding","-I",S11,"-I",BASE]
    for source,binary in [(ROOT/"color.c",lib),(ROOT/"../../s14/color/color.c",prev)]:
        check_call(["gcc",*opts,"-O2","-shared","-fPIC",source,"-o",binary])
    check_call(["arm-none-eabi-gcc",*opts,"-O2","-mcpu=arm946e-s","-marm","-nostdlib",
                "-Wl,-Ttext=0x10000","-Wl,-e,film_workspace",ROOT/"color.c","-o",elf,"-lgcc"])
    check_call(["arm-none-eabi-size",elf])
    check_call(["arm-none-eabi-objcopy","-O","binary",elf,blob])
    old,new,arm=Native(prev),Native(lib),Arm(elf,blob)
    new.reject()
    print("ARM workspace / context:",arm.call("workspace",5184,3456),arm.call("context_bytes"))
    assert max(new.size(i,i) for i in range(1,5185)) <= 1048000
    rng=random.Random(700)
    arm_resume(arm,new)
    for i,w,h in [(9,1,1),(2,137,31),(10,585,121),(8,1365,73),(9,5184,107)]:
        native_resume(new,i,w,h)
    for w,h in [(1,1),(2,7),(3,7),(19,2),(57,1),(43,16),(584,127),(585,121),(1364,43),
                (1365,43),(1801,49),(13,1902),(2924,103),(2925,103),(37,3456),(1,5184),
                (5184,1),(5184,107)]:
        rgb=chart(w,h)
        noise=rng.randbytes(w*h*3)
        for look in IDS:
            for data in [rgb,noise]:
                out=new.run(look,w,h,data,inplace=True,fill=0x37)
                assert out==old.run(look,w,h,data),(look,w,h)
                if w==43 or (look in (6,9,10) and (w,h) in [(2,7),(584,127),(1365,43),(5184,107)]):
                    assert out==arm.run(look,w,h,data),(look,w,h,"ARM")
    print("PASS bit-exact chart and noise vs S14, 10 films, borders, resume, host vs ARM")
    if os.environ.get("PHOTO")=="1":
        # Read a centred native-resolution test window from the existing project
        # photograph without saving any intermediate or processed image.
        picture = ROOT.parents[2]/"design/Studio-700D/project/compare/00-original-3059.jpg"
        path = check_output(["wslpath","-w",picture]).decode().rstrip()
        cmd = r"""
        $ErrorActionPreference='Stop'
        Add-Type -AssemblyName System.Drawing
        $bmp=[Drawing.Bitmap]::new('PATH')
        try {
            $win=[Drawing.Rectangle]::new(8,6,5184,3456)
            $data=$bmp.LockBits($win,[Drawing.Imaging.ImageLockMode]::ReadOnly,
                          [Drawing.Imaging.PixelFormat]::Format24bppRgb)
            try {
                $stream=[Console]::OpenStandardOutput()
                $line=[byte[]]::new(5184*3)
                for ($y=0;$y -lt 3456;$y++) {
                    $ptr=[IntPtr]::Add($data.Scan0,$y*$data.Stride)
                    [Runtime.InteropServices.Marshal]::Copy($ptr,$line,0,$line.Length)
                    $stream.Write($line,0,$line.Length)
                }
            } finally { $bmp.UnlockBits($data) }
        } finally { $bmp.Dispose() }
        """.replace("PATH",path.replace("'","''"))
        from subprocess import Popen
        binary = temp/"photo"
        check_call(["gcc",*opts,BASE/"photo.c","-O2","-ldl","-o",binary])
        with Popen(["powershell.exe","-NoProfile","-Command",cmd],stdout=-1) as decoder:
            stats=check_output([binary,prev,lib],cwd=S11,stdin=decoder.stdout).decode()
            print(stats)
            assert len(stats.splitlines())==10 and all(line.endswith("peak 0") for line in stats.splitlines())
            assert decoder.wait()==0
    if os.environ.get("SANITIZE")=="1":
        binary=temp/"stress"
        check_call(["gcc",*opts,ROOT/"color.c",S11/"stress.c","-O1","-fno-omit-frame-pointer",
                    "-fsanitize=address,undefined","-fno-sanitize-recover=all",
                    "-no-pie","-o",binary])
        check_call([binary],cwd=S11)


if __name__=="__main__":
    with TemporaryDirectory(dir="/tmp") as folder:
        test(Path(folder))
