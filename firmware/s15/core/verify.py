"""Compare real 700D S14 and candidate ARM code in memory. No camera/card I/O.

WSL from the project root:
    source ~/ml700d-work/env.sh
    python3 -B firmware/s15/core/verify.py
Optional argument: absolute path to the candidate's own temporary source tree.
"""
from pathlib import Path
import struct
import sys
import tempfile
from unicorn import UC_HOOK_BLOCK, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

ROOT = Path(__file__).resolve().parents[3]
WORK = Path.home() / "ml700d-work"
TREE = Path(sys.argv[1]) if len(sys.argv) == 2 else Path((WORK / "s15.path").read_text().strip())
sys.path.insert(0, str(ROOT / "tools"))
sys.argv[1:] = ["--s14"]
import arm_test as arm

REF = arm.DIR
CARD = arm.CARD
PACK = (CARD / "ML/data/zh_cn.bin").read_bytes()
BASE = 0x170000
DISPLAY = arm.DISPLAY
FULL = DISPLAY - 31 * 960 - 120
INITIAL = bytes([0xa5]) * (960 * 542)
MASK = 0xffffffff


def packed(*words):
    return struct.pack(f"<{len(words)}I", *words)


class Camera(arm.ARM):
    def __init__(self, build):
        with tempfile.TemporaryDirectory() as tmp:
            arm.DIR = build
            arm.CARD = Path(tmp)
            (arm.CARD / "autoexec.bin").symlink_to(build / "autoexec.bin")
            (arm.CARD / "ML").symlink_to(CARD / "ML")
            self.fills = []
            super().__init__(PACK)
        self.slots = 0

    def shim(self, uc, address, size, name):
        if name == "bmp_fill":
            self.fills.append([uc.reg_read(r) for r in arm.REGS] + [self.word(uc.reg_read(UC_ARM_REG_SP))])
        super().shim(uc, address, size, name)

    def count(self, uc, address, size, data):
        self.slots += size // 4

    def measured(self, f, *args):
        self.slots = 0
        self.uc.ctl_remove_cache(0x1000, 0x120000)
        hook = self.uc.hook_add(UC_HOOK_BLOCK, self.count)
        try:
            f(*args)
            return self.slots
        finally:
            self.uc.hook_del(hook)

    def draw(self, text, font, flags, x=50, y=32):
        bitmap = self.word(self.sym["font_dynamic"] + 12 * font + 8)
        return self.call("rbf_draw_utf8_string", bitmap, x & MASK, y & MASK,
                         self.put(text, BASE), flags | (font << 16) | 0x2403)

    def render(self, *args):
        self.uc.mem_write(FULL, INITIAL)
        self.fills.clear()
        width = self.draw(*args)
        screen = self.uc.mem_read(FULL, len(INITIAL))
        assert screen[:960] == INITIAL[:960] and screen[-960:] == INITIAL[-960:]
        return width, screen, list(self.fills)


def compare(label, before, after):
    print(f"{label}: {before} -> {after} ARM slots ({(after / before - 1) * 100:+.2f}%)")


def glyphs(a, b):
    for c in (a, b):
        c.call("_load_fonts")
        assert c.call("rbf_language_available")
    _, _, _, _, n, _, start = struct.unpack_from("<7I", PACK)
    text = "".join(chr(struct.unpack_from("<H", PACK, start + 36*i)[0]) for i in range(n))
    shadow = 1 << 19
    count = 0

    def same(*args):
        nonlocal count
        x = a.render(*args)
        y = b.render(*args)
        if x != y:
            off = next((i for i, (p, q) in enumerate(zip(x[1], y[1])) if p != q), None)
            raise AssertionError((args, x[0], y[0], off, x[2][:2], y[2][:2]))
        count += 1

    for fid in range(5):
        for flag in (0, shadow):
            for i in range(0, n, 26):
                same(text[i:i+26], fid, flag)
            for align in range(4):
                for fill in (0, 1 << 23):
                    for clip in (0, 5 << 26):
                        same("光圈 ISO\n\n  快门 1/20\n胶片", fid,
                             flag | (align << 24) | fill | clip, 300, 50)
            for x in (-150, -144, -121, -120, -119, 816, 838, 839, 840, 841):
                for y in (-65, -32, -30, 478, 501, 510, 511):
                    same("胶片", fid, flag, x, y)
            same("未知\u0378\n测光", fid, flag)
            same("中文", fid, flag | 0xff00)
    print(f"PASS {n} glyphs, 5 RBF fonts, 2 outlines, {count} frames and fill call sequences")
    for fid in (0, 2, 4):
        for flag in (0, shadow):
            args = ("快门光圈胶片照片风格确认返回关闭开启白平衡自动对焦", fid, flag)
            same(*args)
            compare(f"warm text font={fid}, outline={int(bool(flag))}",
                    a.measured(a.draw, *args), b.measured(b.draw, *args))


class Fixture:
    """Module ABI fixture for armv5te: 64 module_entry_t records, 184 bytes each."""
    def __init__(self, c):
        self.c = c
        self.trace = []
        self.values = {}
        self.event = BASE + 0x10000
        self.handlers = BASE + 0x20000
        self.row = c.sym["module_list"]
        c.uc.mem_write(self.event, packed(0, 0, 0, 3))
        for n in ("_module_load_all", "module_menu_update", "display_filter_get_buffers"):
            proc = c.sym[n]
            c.uc.hook_add(UC_HOOK_CODE, self.hook, n, proc, proc)
        c.uc.hook_add(UC_HOOK_CODE, self.hook, "cb", self.handlers, self.handlers+0xfff)
        c.uc.mem_write(c.sym["module_autoload_disabled"], packed(1))
        c.uc.mem_write(c.sym["ml_shutdown_requested"], packed(1))

    def hook(self, uc, addr, size, name):
        result = 0
        ctx = uc.reg_read(UC_ARM_REG_R0)
        if name == "display_filter_get_buffers":
            uc.mem_write(ctx, packed(0x440000))
            uc.mem_write(uc.reg_read(UC_ARM_REG_R1), packed(0x480000))
        if name == "cb":
            index = (addr - self.handlers) // 4
            self.trace.append((index, ctx if not (0x6f0000 < ctx < 0x710000) else "buffers"))
            result = self.values.get(index, 0)
        uc.reg_write(UC_ARM_REG_R0, result)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def module(self, n, callbacks):
        ptr = BASE + 512 * n
        self.c.uc.mem_write(self.row + n*184 + 160, packed(ptr, 0, 1, 1, 0))
        for i, (kind, ident, value) in enumerate(callbacks):
            self.values[ident] = value
            self.c.uc.mem_write(ptr + 20*i, packed(BASE, BASE, kind, self.handlers+4*ident, 1000+ident))
        self.c.uc.mem_write(ptr + len(callbacks)*20, bytes(20))

    def run(self, name, *args):
        self.trace.clear()
        result = self.c.call(name, *args)
        return result, list(self.trace)


def modules(old, new):
    a, b = Fixture(old), Fixture(new)

    def eq(name, *args):
        ref = a.run(name, *args)
        test = b.run(name, *args)
        assert ref == test, (name, args, ref, test)
        return ref

    def measure(desc, name, *args):
        compare(desc, old.measured(old.call, name, *args), new.measured(new.call, name, *args))

    for t in (a, b):
        t.module(0, [(6, 1, 0), (8, 2, 1), (7, 3, 1)])
        t.module(3, [(4, 4, 0), (6, 5, 0), (6, 6, 0)])
        t.module(31, [(4, 7, 1), (9, 8, 0), (14, 9, 0)])
        t.module(32, [(6, 10, 0), (7, 11, 1), (8, 12, 1)])
        t.module(63, [(6, 13, 0), (8, 14, 1), (0x3456, 15, 11)])
    eq("module_exec_cbr", 6)  # pre-publication fallback
    eq("handle_module_keys", a.event)
    for c in (old, new):
        c.call("module_load_task", 0)
    assert new.word(new.sym["cbr_index_ready"]) == 1
    for kind in range(15):
        eq("module_exec_cbr", kind)
    assert eq("module_exec_cbr", 0x3456) == (11, [(15, 1015)])
    assert [x[0] for x in eq("handle_module_keys", a.event)[1]] == [2,3,3,3,11,11,11,12,14]
    assert eq("module_display_filter_enabled") == (1, [(4,0), (7,0)])
    assert eq("module_display_filter_update") == (1, [(7,"buffers")])
    measure("CBR unobserved clock", "module_exec_cbr", 5)
    measure("CBR one subscriber", "module_exec_cbr", 9)
    measure("CBR four subscribers, five callbacks", "module_exec_cbr", 6)
    measure("CBR wheel x3", "handle_module_keys", a.event)
    for t in (a, b):
        t.values[11] = 0
        t.values[10] = MASK
        t.c.uc.mem_write(t.row+184*3+172, packed(0))  # disabled for next boot
    assert [x[0] for x in eq("handle_module_keys", a.event)[1]] == [2,3,3,3,11,11,11]
    assert eq("module_exec_cbr", 6)[0] == MASK
    for t in (a,b):
        t.c.uc.mem_write(t.row+184*32+168, packed(0))
    assert [x[0] for x in eq("module_exec_cbr", 6)[1]] == [1,5,6,13]
    eq("module_shutdown")
    assert not new.word(new.sym["cbr_index_ready"])
    eq("module_exec_cbr", 6)
    print("PASS callbacks, 0..14, extension, filters, grouped wheel, STOP/error, live valid and shutdown")


if __name__ == "__main__":
    old, new = Camera(REF), Camera(TREE / "platform/700D.115/build")
    modules(old, new)
    glyphs(old, new)
