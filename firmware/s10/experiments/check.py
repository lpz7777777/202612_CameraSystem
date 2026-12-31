"""Offline only. Run under WSL with the same environment as tools/arm_test.py."""
import ctypes as c
import os
from pathlib import Path
from subprocess import check_call, check_output
from tempfile import TemporaryDirectory

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP)

ROOT = Path(__file__).resolve().parent
raw = check_output(["node", ROOT / "tables.cjs"])
assert raw == (ROOT / "looks.bin").read_bytes() and len(raw) == 7690
tables = [raw[n:n+769] for n in range(0, len(raw), 769)]
assert len(set(tables)) == 10

# Four pairs of luma extremes, every combination of eight chroma edge cases,
# plus a neutral 256-level ramp. Rows start at unaligned byte addresses.
edge = [0, 1, 2, 126, 127, 128, 129, 255]
steps = b"".join(bytes((0, y, 0, y)) for y in range(256))
samples = steps + b"".join(bytes((u, a, v, b)) for u in edge for v in edge
                           for a, b in [(0, 255), (255, 0), (1, 2), (254, 255)])
guard = b"\xA5" * 13


def reference(t):
    def signed(v):
        return v - 256 if v >= 128 else v

    def color(byte, offset):
        value = (signed(byte) * t[768] + 64) // 128 + signed(offset)
        return min(127, max(-128, value)) % 256

    out = bytearray()
    for j in range(0, len(samples), 4):
        u, y0, v, y1 = samples[j:j+4]
        k = (y0 + y1) // 2
        out.extend((color(u, t[256+k]), t[y0], color(v, t[512+k]), t[y1]))
    return bytes(out)


def test(temp):
    os.environ["TMPDIR"] = str(temp)
    shared, obj, text = (temp / n for n in ("row.so", "row.o", "row.bin"))
    opts = ["-std=c11", "-Wall", "-Wextra", "-Werror", "-Os", ROOT / "lv_row.c"]
    check_call(["gcc", *opts, "-shared", "-fPIC", "-o", shared])
    check_call(["arm-none-eabi-gcc", *opts, "-march=armv5te", "-marm", "-ffreestanding",
                "-c", "-o", obj])
    check_call(["arm-none-eabi-size", obj])
    # This small standalone kernel has no external calls or relocations.
    assert b" R_ARM_" not in check_output(["arm-none-eabi-objdump", "-r", obj])
    check_call(["arm-none-eabi-objcopy", "-O", "binary", "-j", ".text", obj, text])
    entry = next(int(line.split()[0], 16) for line in
                 check_output(["arm-none-eabi-nm", obj]).splitlines() if line.endswith(b" T lv_row"))
    fn = c.CDLL(str(shared)).lv_row
    fn.argtypes = [c.c_void_p, c.c_void_p, c.c_uint, c.c_void_p]
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x10000, 0x10000)
    cpu.mem_write(0x10000, text.read_bytes())
    src, dst, lut = 0x12000, 0x14000, 0x16000
    for n, table in enumerate(tables + [bytes(range(256)) + bytes(512) + bytes([128])]):
        assert sorted(table[:256]) == list(table[:256])
        expected = reference(table)
        if n == 9:
            assert not any(expected[::2])  # Tri-X neutral
        if n == 10:
            assert expected == samples     # signed chroma round trip
        source = guard + samples + guard
        blank = guard + bytes(len(samples)) + guard
        target = guard + expected + guard
        ib = c.create_string_buffer(source, len(source))
        ob = c.create_string_buffer(blank, len(blank))
        a, b = c.addressof(ib) + len(guard), c.addressof(ob) + len(guard)
        assert not fn(a, b, 3, table) and not fn(a, a+1, 4, table)
        assert not fn(a, a, 4, table) and not fn(None, b, 4, table)
        assert fn(a, b, 0, table) and ob.raw == blank
        assert fn(a, b, len(samples), table) == 1
        assert ib.raw == source and ob.raw == target
        cpu.mem_write(src, source)
        cpu.mem_write(dst, blank)
        cpu.mem_write(lut, table)
        for reg, value in [(UC_ARM_REG_R0, src + len(guard)), (UC_ARM_REG_R1, dst + len(guard)),
                           (UC_ARM_REG_R2, len(samples)), (UC_ARM_REG_R3, lut),
                           (UC_ARM_REG_LR, 0x11000), (UC_ARM_REG_SP, 0x1F000)]:
            cpu.reg_write(reg, value)
        cpu.emu_start(0x10000 + entry, 0x11000, count=200000)
        assert cpu.reg_read(UC_ARM_REG_PC) == 0x11000 and cpu.reg_read(UC_ARM_REG_R0) == 1
        assert cpu.mem_read(src, len(source)) == source and cpu.mem_read(lut, len(table)) == table
        assert cpu.mem_read(dst, len(target)) == target
    print("PASS host / ARMv5TE / Python, 10 recipes + identity,", len(samples)//4, "UYVY pairs each")


if __name__ == "__main__":
    with TemporaryDirectory(dir=ROOT) as tmp:
        test(Path(tmp))
