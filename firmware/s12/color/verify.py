# SPDX-License-Identifier: GPL-2.0-or-later
"""WSL only. Node, arm-none-eabi-gcc, GCC and Unicorn 2. No card I/O."""
from collections import Counter
import ctypes as c
import os
from pathlib import Path
from random import Random
from subprocess import check_call, check_output
import sys
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
PREV = ROOT.parent.parent / "s11/color"
sys.path.insert(0, str(PREV))
from check import Arm, Native, IDS, STOCK, change, chart


def statistics(a, b):
    assert len(a) == len(b)
    hist = Counter(abs(x-y) for x,y in zip(a,b))
    p99 = next(i for i in range(256) if sum(v for x,v in hist.items() if x<=i)*100>=len(a)*99)
    return round(sum(k*v for k,v in hist.items())/len(a), 5), p99, max(hist)


def compare(old, new, w, h, texture, ids, use_js=False):
    rgb = chart(w,h) if texture else Random(700).randbytes(3*w*h)
    if use_js:
        reference = check_output(["node", PREV/"reference.cjs", str(w), str(h), str(int(texture)),
                                  *map(str,ids)], input=rgb)
    metrics, web = [], []
    for j,i in enumerate(ids):
        data = STOCK[i] if texture else change(STOCK[i], [20,21,22])
        ref = old.run(i,w,h,rgb,data)
        out = new.run(i,w,h,rgb,data)
        metrics.append(statistics(ref, out))
        if use_js:
            web.append(statistics(reference[j*len(rgb):(j+1)*len(rgb)],out))
    for source, rows in [("S11",metrics), ("JS",web)]:
        if not rows:
            continue
        mae,p99,worst = map(max,zip(*rows))
        print(f"{w}x{h} vs {source}, {len(ids)} looks, texture={texture}; worst per-look "
              f"MAE {mae}, 99th percentile {p99}, max {worst}")
        if not texture:
            assert mae < .36 and p99 <= 2 and worst <= 6
        elif max(w,h)<1000:
            assert mae < .45 and p99 <= 4 and worst <= 8
        else:
            assert mae < 1.5 and p99 < 16 and worst < 28


def native_resume(host, i, w, h):
    """Move workspace and LUT, poison old addresses, resume during fill, output and drain."""
    rgb = chart(w,h)
    expected = host.run(i,w,h,rgb)
    n,ctx = host.size(w,h),host.so.film_context_bytes()
    assert 0<ctx<n and ctx%8 == 0 and n<=1048000
    stride = 3*w
    lut = c.create_string_buffer(STOCK[i])
    work = c.create_string_buffer(n)
    line = c.create_string_buffer(stride)
    restore = host.so.film_resume
    restore.argtypes = host.init.argtypes+[c.c_void_p]
    assert host.init(work,n,lut,len(STOCK[i]),i,w,h)
    output = bytearray()
    for y in range(2*h):
        if y in (0,1,4,23,42,43,44,49,h//2,h-1,h,h+1,h+3,h+13):
            saved = c.create_string_buffer(work.raw[:ctx],ctx)
            trailing = work.raw[ctx:n]
            # Stray saved pointers must never be used, including the LUT address.
            c.memset(saved,0xa5,2*c.sizeof(c.c_void_p))
            c.memset(work,0xff,n)
            c.memset(lut,0x77,len(STOCK[i]))
            new_work = c.create_string_buffer(n)
            new_lut = c.create_string_buffer(STOCK[i])
            args = (new_work,n,new_lut,len(STOCK[i]),i,w,h)
            assert not restore(*args,None)
            assert not restore(*args,new_work)
            assert not restore(*args,c.addressof(saved)+1)
            assert not restore(new_work,n,STOCK[1],len(STOCK[1]),1,w,h,saved)
            assert restore(*args,saved)
            c.memmove(c.addressof(new_work)+ctx,trailing,n-ctx)
            work,lut = new_work,new_lut
        if y<h:
            c.memmove(line,rgb[y*stride:(y+1)*stride],stride)
        state = host.row(work,line if y<h else None,line)
        assert state in (0,1)
        if state:
            output.extend(line.raw)
            if len(output)==len(expected):
                break
    assert output == expected


def arm_resume(cpu,host):
    w,h,i = 137,31,9
    rgb = chart(w,h)
    n,ctx = cpu.call("workspace",w,h),cpu.call("context_bytes")
    w0,w1,asset,buf,saved = 0x100010,0x200010,0x40000,0x300014,0x390000
    assert ctx%8 == 0
    cpu.cpu.mem_write(asset,STOCK[i])
    assert cpu.call("init",w0,n,asset,len(STOCK[i]),i,w,h) == 1
    result = bytearray()
    for y in range(2*h):
        if y in (1,13,h,h+1):
            cpu.cpu.mem_write(saved,bytes(cpu.cpu.mem_read(w0,ctx)))
            cpu.cpu.mem_write(saved,b"\xff"*8)
            trailing = bytes(cpu.cpu.mem_read(w0+ctx,n-ctx))
            cpu.cpu.mem_write(w0,b"\x33"*n)
            assert cpu.call("resume",w1,n,asset,len(STOCK[i]),i,w,h,saved)==1
            cpu.cpu.mem_write(w1+ctx,trailing)
            w0,w1 = w1,w0
        if y<h:
            cpu.cpu.mem_write(buf,rgb[y*w*3:(y+1)*w*3])
        state = cpu.call("row",w0,buf if y<h else 0,buf)
        assert state in (0,1)
        if state:
            result.extend(cpu.cpu.mem_read(buf,w*3))
            if len(result)==len(rgb):
                break
    assert result == host.run(i,w,h,rgb)


def test(temp):
    os.environ["TMPDIR"] = str(temp)
    lib,prev,elf,blob = (temp/name for name in ("new.so","old.so","test.elf","test.bin"))
    opts = ["-std=c11","-Wall","-Wextra","-Werror","-ffreestanding","-I",PREV]
    for source,binary in [(ROOT/"color.c",lib),(PREV/"color.c",prev)]:
        check_call(["gcc",*opts,"-O2","-shared","-fPIC",source,"-o",binary])
    check_call(["arm-none-eabi-gcc",*opts,"-Os","-mcpu=arm946e-s","-marm","-nostdlib",
                "-Wl,-Ttext=0x10000","-Wl,-e,film_workspace",ROOT/"color.c","-o",elf,"-lgcc"])
    check_call(["arm-none-eabi-size",elf])
    check_call(["arm-none-eabi-objcopy","-O","binary",elf,blob])
    old,new,arm = Native(prev),Native(lib),Arm(elf,blob)
    new.reject()
    print("ARM 5184x3456 workspace / context:",arm.call("workspace",5184,3456),
          arm.call("context_bytes"))
    # At fixed longest edge, width and lookahead are monotone.
    assert max(new.size(i,i) for i in range(1,5185)) <= 1048000
    output = set()
    for i in IDS:
        rgb = chart(43,16)
        out = new.run(i,43,16,rgb)
        assert arm.run(i,43,16,rgb)==out==new.run(i,43,16,rgb,inplace=True)
        output.add(out)
    assert len(output)==10
    for w,h in [(1,1),(3,7),(19,2),(57,1),(584,127),(585,121),(1364,43),(1365,43),
                (1801,49),(13,1902),(2924,103),(2925,103),(37,3456),(1,5184),
                (5184,1),(5184,107)]:
        rgb = chart(w,h)
        out = new.run(9,w,h,rgb)
        assert out == new.run(9,w,h,rgb,inplace=True,fill=0x37)
        if (w,h) in [(1,1),(1365,43),(5184,1),(2925,103)]:
            assert out == arm.run(9,w,h,rgb)
    for i,w,h in [(9,1,1),(2,137,31),(10,585,121),(8,1365,73),(9,5184,107)]:
        native_resume(new,i,w,h)
    arm_resume(arm,new)
    rgb = chart(256,66)
    out = new.run(9,256,66,rgb)
    for channel in [20,21,22]:
        assert new.run(9,256,66,rgb,change(STOCK[9],[channel])) != out
    print("Host and ARM agree, relocated resumes identical; corrupt files, borders, in-place, "
          "all ten looks and texture ablation OK")
    compare(old,new,512,128,False,IDS,True)
    compare(old,new,512,128,True,IDS,True)
    compare(old,new,1801,73,True,[9],True)
    compare(old,new,5184,109,True,IDS,True)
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
        check_call(["gcc",*opts,ROOT/"photo.c","-O2","-ldl","-o",binary])
        with Popen(["powershell.exe","-NoProfile","-Command",cmd],stdout=-1) as decoder:
            check_call([binary,prev,lib],cwd=PREV,stdin=decoder.stdout)
            assert decoder.wait()==0
    if os.environ.get("SANITIZE")=="1":
        # Keep the one-file host fixture in S11, but all builds and files in S12.
        binary = temp/"stress"
        check_call(["gcc",*opts,ROOT/"color.c",PREV/"stress.c","-O1","-fno-omit-frame-pointer",
                    "-fsanitize=address,undefined","-fno-sanitize-recover=all",
                    "-no-pie","-o",binary])
        check_call([binary],cwd=PREV)


if __name__=="__main__":
    check_call(["node",PREV/"generate.cjs","--check"])
    with TemporaryDirectory(dir=ROOT) as folder:
        test(Path(folder))
