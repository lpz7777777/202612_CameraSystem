# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline only, run from the WSL ML environment with Node, Python and Unicorn."""
import ctypes as c
import os
import random
from binascii import crc32
from pathlib import Path
from struct import pack
from subprocess import check_call, check_output
from tempfile import TemporaryDirectory

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP)

ROOT = Path(__file__).resolve().parent
IDS = range(1, 11)
STOCK = {i:(ROOT / "pack" / f"{i:02}.BIN").read_bytes() for i in IDS}
GUARD = b"\xa5" * 20
SENTINEL = 0x30000
# Unoptimized scalar implementation, captured before ARM tuning.
BASELINE = {
    (43,16): [0x0657675f, 0x5624105a, 0x609ee17f, 0x9beeeb1d, 0xbfa7c177,
              0x4e61efb2, 0x6ddebb75, 0x85fac7fa, 0x9f054c92, 0x989064ff],
    (1365,43): [0x89520c4c, 0x71ce97b5, 0x2732af45, 0xe81234e0, 0xc4183493,
                0x5054a0ed, 0x6ed8eb3d, 0x2636506e, 0x76f6fd02, 0xf6f4ac85],
    (5184,109): [0xadb63534, 0xb6f5d841, 0x5885201a, 0xeb68ad5b, 0x6fd04fb9,
                 0x72852765, 0xea403192, 0x1b327480, 0x4b33f7f7, 0x0406b3c3]
}


def change(stock, remove):
    """Hash again after disabling one or more spatial effects in a test fixture."""
    buf = bytearray(stock)
    for i in remove:
        buf[i] = 0
    fnv = 2166136261
    for v in buf[:16]+buf[20:]:
        fnv = ((fnv ^ v) * 16777619) & 0xffffffff
    buf[16:20] = pack("<I", fnv)
    return bytes(buf)


class Native:
    def __init__(self, lib):
        self.so = c.CDLL(str(lib))
        self.size = self.so.film_workspace
        self.size.argtypes = [c.c_uint] * 2
        self.init = self.so.film_init
        self.init.argtypes = [c.c_void_p, c.c_uint, c.c_void_p] + [c.c_uint] * 4
        self.row = self.so.film_row
        self.row.argtypes = [c.c_void_p] * 3

    def reject(self):
        w, h = 104, 57
        size = self.size(w, h)
        work = c.create_string_buffer(size)
        data = STOCK[1]
        assert not self.size(0, 2) and not self.size(5185, 1)
        assert not self.size(1, 0) and not self.size(1, 5185)
        assert not self.init(work, size, data, len(data), 2, w, h)
        assert not self.init(work, size, data, len(data)-1, 1, w, h)
        assert not self.init(work, size-1, data, len(data), 1, w, h)
        assert not self.init(work, size, work, len(data), 1, w, h)
        assert not self.init(c.addressof(work)+1, size, data, len(data), 1, w, h)
        for k in (0, 4, 5, 6, 7, 8, 12, 16, 21, 23, 45, 64, len(data)-1):
            bad = data[:k]+bytes((data[k]^4,))+data[k+1:]
            assert not self.init(work, size, bad, len(data), 1, w, h)
        assert self.init(work, size, data, len(data), 1, w, h)
        assert self.row(work, None, work) == -1
        assert self.row(work, work, None) == -1

    def run(self, i, w, h, rgb, data=None, inplace=False, fill=0x81):
        data = data or STOCK[i]
        size = self.size(w, h)
        assert 0 < size <= 1048576
        memory = c.create_string_buffer(GUARD + bytes((fill,))*size + GUARD)
        work = c.addressof(memory) + len(GUARD)
        assert self.init(work, size, data, len(data), i, w, h)
        stride = w*3
        assert len(rgb) == stride*h
        src = c.create_string_buffer(rgb)
        out = c.create_string_buffer(GUARD+bytes(stride)+GUARD)
        outp = c.addressof(out) + len(GUARD)
        result = bytearray()
        for y in range(h*2):
            p = c.addressof(src)+stride*y if y<h else None
            if inplace and p:
                c.memmove(outp, p, stride)
                p = outp
            produced = self.row(work, p, outp)
            assert produced in (0, 1)
            assert out.raw[:20] == GUARD == out.raw[-21:-1]
            if produced:
                result.extend(out.raw[20:-21])
                if len(result) == len(rgb):
                    break
        assert len(result) == len(rgb)
        assert self.row(work, None, outp) == -1
        assert src.raw[:-1] == rgb
        assert memory.raw[:20] == GUARD == memory.raw[-21:-1]
        if i == 10:
            assert result[::3] == result[1::3] == result[2::3]
        return bytes(result)


class Arm:
    def __init__(self, elf, blob):
        nm = check_output(["arm-none-eabi-nm", elf]).decode().splitlines()
        self.pc = {n.split()[-1]:int(n.split()[0], 16) for n in nm if " T film_" in n}
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.cpu.mem_map(0x10000, 0x400000)
        self.cpu.mem_write(0x10000, blob.read_bytes())

    def call(self, name, *args):
        cpu = self.cpu
        regs = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
        for reg, val in zip(regs, args):
            cpu.reg_write(reg, val)
        sp = 0x3ff000
        cpu.reg_write(UC_ARM_REG_LR, SENTINEL)
        cpu.reg_write(UC_ARM_REG_SP, sp)
        if len(args)>4:
            cpu.mem_write(sp, b"".join(pack("<I", a) for a in args[4:]))
        cpu.emu_start(self.pc["film_"+name], SENTINEL, count=12_000_000)
        assert cpu.reg_read(UC_ARM_REG_PC) == SENTINEL
        assert cpu.reg_read(UC_ARM_REG_SP) == sp
        return cpu.reg_read(UC_ARM_REG_R0)

    def run(self, i, w, h, rgb):
        size = self.call("workspace", w, h)
        data = STOCK[i]
        work, asset, io = 0x100014, 0x40000, 0x300014
        cpu = self.cpu
        cpu.mem_write(asset, data)
        cpu.mem_write(work-20, GUARD + b"\x37"*size + GUARD)
        assert self.call("init", work, size, asset, len(data), i, w, h) == 1
        stride = 3*w
        result = bytearray()
        for y in range(h*2):
            row = rgb[y*stride:(y+1)*stride] if y<h else bytes(stride)
            cpu.mem_write(io-20, GUARD+row+GUARD)
            produced = self.call("row", work, io if y<h else 0, io)
            assert produced in (0, 1)
            assert cpu.mem_read(io-20, 20) == GUARD == cpu.mem_read(io+stride, 20)
            if produced:
                result.extend(cpu.mem_read(io, stride))
                if len(result) == len(rgb):
                    break
        assert len(result) == len(rgb)
        assert cpu.mem_read(work-20, 20) == GUARD == cpu.mem_read(work+size, 20)
        assert cpu.mem_read(asset, len(data)) == data
        return result


def chart(w, h):
    rng = random.Random(700)
    def rgb(x, y):
        if x < w//3:
            return bytes([x * 3 * 255 // w])*3
        if x < w*2//3:
            return bytes([255 if (x//31+y//41)%2 else 23])*3
        return rng.randbytes(3)
    return b"".join(rgb(x, y) for y in range(h) for x in range(w))


def compare(host, w, h, ids, texture):
    rgb = chart(w,h)
    reference = check_output(["node", ROOT/"reference.cjs", str(w), str(h), str(int(texture)),
                              *map(str,ids)], input=rgb)
    n = len(rgb)
    assert len(reference) == n*len(ids)
    mean, worst = [], []
    for j, i in enumerate(ids):
        data = STOCK[i] if texture else change(STOCK[i], [20,21,22])
        out = host.run(i, w, h, rgb, data)
        error = bytes(abs(x-y) for x,y in zip(out,reference[j*n:(j+1)*n]))
        mean.append(sum(error)/n)
        worst.append(max(error))
    print(f"JS {w}x{h}, stocks {list(ids)}, texture {texture}, per-stock MAE "
          f"{min(mean):.5f}..{max(mean):.5f}, max channel error {max(worst)}")
    if not texture:
        assert max(mean) < .01 and max(worst) <= 1
    elif max(w,h) < 1000:
        assert max(mean) < .15 and max(worst) <= 2
    else:
        assert max(mean) < 1.0 and max(worst) < 32


def test(temp):
    os.environ["TMPDIR"] = str(temp)
    lib, elf, blob = (temp/n for n in ("test.so","test.elf","test.bin"))
    opts = ["-std=c11", "-Wall", "-Wextra", "-Werror", "-ffreestanding", ROOT/"color.c"]
    check_call(["gcc", *opts, "-O2", "-shared", "-fPIC", "-o", lib])
    check_call(["arm-none-eabi-gcc", *opts, "-Os", "-march=armv5te", "-marm", "-nostdlib",
                "-Wl,-Ttext=0x10000", "-Wl,-e,film_workspace", "-o", elf, "-lgcc"])
    check_call(["arm-none-eabi-size", elf])
    check_call(["arm-none-eabi-objcopy", "-O", "binary", elf, blob])
    host, arm = Native(lib), Arm(elf,blob)
    host.reject()
    print("ARM workspace bytes at 5184x3456:", arm.call("workspace", 5184, 3456))
    for (w,h), expected in BASELINE.items():
        rgb = chart(w,h)
        assert [crc32(host.run(i,w,h,rgb)) for i in IDS] == expected
    rgb = chart(43, 16)
    results = set()
    for i in IDS:
        out = host.run(i, 43, 16, rgb)
        assert arm.run(i, 43, 16, rgb) == out
        assert host.run(i, 43, 16, rgb, inplace=True) == out
        results.add(out)
    assert len(results) == 10
    for w,h in [(1,1),(3,7),(19,2),(57,1),(515,41),(1364,43),(1365,43),(1799,49),
                (13,1902),(2924,103),(2925,103),(37,3456),(1,5184),(5184,1),(5184,107)]:
        rgb = chart(w,h)
        out = host.run(9,w,h,rgb)
        assert host.run(9,w,h,rgb,inplace=True,fill=0x37) == out
        if (w,h) in [(1,1),(1365,43),(5184,1)]:
            assert arm.run(9,w,h,rgb) == out
    rgb = chart(256, 66)
    out = host.run(9,256,66,rgb)
    for channel in [20,21,22]:
        assert host.run(9,256,66,rgb,change(STOCK[9],[channel])) != out
    print("ARMv5 and native byte-identical, 10 distinct looks, guards, malformed assets, "
          "in-place, edge dimensions, grain/halo/sharpness ablation OK")
    compare(host, 257, 127, IDS, False)
    compare(host, 257, 127, IDS, True)
    compare(host, 1801, 73, [9], True)
    compare(host, 5184, 109, IDS, True)
    if os.environ.get("SANITIZE") == "1":
        binary = temp / "stress"
        check_call(["gcc", *opts, ROOT/"stress.c", "-O1", "-fno-omit-frame-pointer",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                    "-no-pie", "-o", binary])
        check_call([binary], cwd=ROOT)


if __name__ == "__main__":
    check_call(["node", ROOT/"generate.cjs", "--check"])
    with TemporaryDirectory(dir=ROOT) as folder:
        test(Path(folder))
