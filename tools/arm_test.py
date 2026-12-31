"""Run the exact shipping ML ARM code for language switching against a memory-backed display.

This is a component test. Canon OS, file access, display and locking are test doubles.
It does not initialize the sensor or boot Canon firmware.
"""
import io
import sys
from pathlib import Path
import struct
import zlib
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP)

PROJECT = Path(__file__).resolve().parents[1]
TAG = next((name for name in ("s15","s14","s13","s12","s11","s10","s9","s8","s7","s6","s5","s4","s3","studio") if "--"+name in sys.argv),"zh")
CARD = PROJECT / ("build/700D.115-" + TAG)
DIR = Path((Path.home() / "ml700d-work" / ("camera.path" if TAG=="zh" else TAG+".path")).read_text().strip()) / "platform/700D.115/build"
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
RETURN, TEMP, DISPLAY = 0x110000, 0x120000, 0x500000
UINT = struct.Struct("<I")
FONT = (4 << 16) | 0xFF01


def save_frame(path, memory):
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    rows = b"".join(b"\0" + bytes(255 if x else 0 for x in memory[i*960:i*960+720])
                    for i in range(225))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B",720,225,8,0,0,0,0))
                     + chunk(b"IDAT",zlib.compress(rows)) + chunk(b"IEND", b""))


class ARM:
    def __init__(self, pack):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.uc.mem_map(0, 0x800000)
        self.uc.mem_map(0xff000000, 0x1000000)
        self.files = {"ml/fonts/" + p.name.lower(): p.read_bytes() for p in (CARD/"ML/fonts").glob("*.rbf")}
        if pack is not None:
            self.files["ml/data/zh_cn.bin"] = pack
        self.heap = 0x200000
        self.clock = 2000
        elf = ELFFile(io.BytesIO((DIR / "magiclantern").read_bytes()))
        self.sym = {s.name:s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
        for seg in elf.iter_segments():
            if seg["p_type"] == "PT_LOAD":
                assert seg.data() in (CARD/"autoexec.bin").read_bytes(), "ELF is from a different build"
                self.uc.mem_write(seg["p_vaddr"], seg.data())
        for api in ("__mem_malloc", "__mem_free", "FIO_GetFileSize", "FIO_OpenFile", "FIO_ReadFile",
                    "FIO_CloseFile", "FIO_SeekSkipFile", "bfnt_char_get_width", "vsnprintf",
                    "create_named_semaphore", "take_semaphore", "give_semaphore", "DryosDebugMsg",
                    "bmp_vram", "bmp_fill", "ml_assert_handler", "beep", "LoadCalendarFromRTC", "printf",
                    "get_ms_clock"):
            addr = self.sym[api]
            self.uc.hook_add(UC_HOOK_CODE, self.shim, api, addr, addr)

    def word(self, addr):
        return UINT.unpack(self.uc.mem_read(addr,4))[0]

    def text(self, addr):
        return bytes(self.uc.mem_read(addr,1024)).split(b"\x00")[0].decode()

    def put(self, text, addr=TEMP):
        self.uc.mem_write(addr, text.encode()+b"\x00")
        return addr

    def shim(self, uc, address, size, name):
        a,b,c,d = [uc.reg_read(r) for r in REGS]
        answer = 0
        if name == "__mem_malloc":
            answer = self.heap
            self.heap += (a + 7) & ~7
            assert self.heap < 0x400000
        elif name == "FIO_GetFileSize":
            key = self.text(a).lower()
            if key not in self.files:
                answer = 1
            else:
                uc.mem_write(b, UINT.pack(len(self.files[key])))
        elif name == "FIO_OpenFile":
            self.file = io.BytesIO(self.files[self.text(a).lower()])
            answer = 1
        elif name == "FIO_SeekSkipFile":
            # AAPCS aligns the 64-bit position to r2/r3. whence is on the stack.
            answer = self.file.seek(c | (d << 32), self.word(uc.reg_read(UC_ARM_REG_SP)))
            uc.reg_write(UC_ARM_REG_R1, 0)
        elif name == "FIO_ReadFile":
            part = self.file.read(c)
            uc.mem_write(b, part)
            answer = len(part)
        elif name == "bfnt_char_get_width":
            answer = 16
        elif name == "vsnprintf":
            fmt = self.text(c)
            value = (fmt % self.text(self.word(d))) if "%s" in fmt else fmt
            answer = len(value.encode())
            uc.mem_write(a, value.encode()[:b] + b"\0")
        elif name == "bmp_vram":
            answer = DISPLAY
        elif name == "create_named_semaphore":
            answer = 1
        elif name == "LoadCalendarFromRTC":
            uc.mem_write(a, struct.pack("<6I", 0, 0, 12, 20, 11, 126))
        elif name == "get_ms_clock":
            self.clock += 500
            answer = self.clock
        elif name in ("ml_assert_handler", "beep"):
            raise AssertionError((name, hex(uc.reg_read(UC_ARM_REG_LR))))
        uc.reg_write(UC_ARM_REG_R0, answer)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def call(self, name, *args, limit=6000000):
        uc = self.uc
        for r,v in zip(REGS,args):
            uc.reg_write(r,v)
        uc.reg_write(UC_ARM_REG_SP, 0x700000)
        for i,v in enumerate(args[4:]):
            uc.mem_write(0x700000+4*i, UINT.pack(v))
        uc.reg_write(UC_ARM_REG_LR, RETURN)
        try:
            uc.emu_start(self.sym[name], RETURN, count=limit)
            assert uc.reg_read(UC_ARM_REG_PC) == RETURN, "instruction limit"
        except Exception:
            print("Failure in",name, "at",hex(uc.reg_read(UC_ARM_REG_PC)), "LR",hex(uc.reg_read(UC_ARM_REG_LR)))
            raise
        return uc.reg_read(UC_ARM_REG_R0)

    def translate(self, text):
        return self.text(self.call("rbf_translate", self.put(text)))

    def paint(self, x, y, text):
        pos = TEMP + 0x1000
        self.uc.mem_write(pos, struct.pack("<II", x, y))
        width = self.call("bmp_string_width", FONT, self.put(text))
        assert width > 0
        actual = self.call("bmp_puts", FONT, pos, pos+4, TEMP)
        assert width == actual == self.word(pos) - x, (text,width,actual)
        data = self.uc.mem_read(DISPLAY+y*960,32*960)
        assert any(any(data[r*960+x:r*960+x+width]) for r in range(32)), text


def test_shelf():
    # Run the linked C decoder. Out-of-bounds pixels would change the guard
    # bytes in the 960-byte pitch, or the regions above and below the screen.
    raw=(CARD/"ML/data/shelf.dat").read_bytes()
    damaged=raw[:1000]+bytes([raw[1000]^8])+raw[1001:]
    for data in (raw[:-1],damaged,raw):
        a=ARM(None)
        a.files["ml/data/shelf.dat"]=data
        a.call("studio_load_rolls",limit=30000000)
        assert bool(a.word(a.sym["roll_data"]))==(data==raw)
    pitch=960
    guard=bytes([0xee])*pitch
    a.uc.mem_write(DISPLAY-pitch,guard*482)
    assert not a.call("shelf_blit",45,0,0,448,60)
    assert not a.call("shelf_blit",1,541,0,180,212)
    assert not a.call("shelf_blit",1,0,269,180,212)
    dy=24 if TAG in ("s5","s6","s7","s8","s9","s10","s11","s12","s13","s14","s15") else 0
    assert a.call("shelf_blit",0,0,65+dy,720,220)
    for id in range(11):
        for i,(x,y,w,h) in enumerate(((296,74,180,212),(474,118,130,153),(620,141,96,113),(136,295,448,60))):
            assert a.call("shelf_blit",1+4*id+i,x,y+(20 if i==3 and dy else dy),w,h)
    assert bytes(a.uc.mem_read(DISPLAY-pitch,pitch))==guard
    assert bytes(a.uc.mem_read(DISPLAY+480*pitch,pitch))==guard
    for i in range(480):
        assert bytes(a.uc.mem_read(DISPLAY+i*pitch+720,240))==guard[:240]
    print("PASS ARM asset checks, 45 images, bounds and row canaries")


def test_panels():
    raw=(CARD/"ML/data/dials.dat").read_bytes()
    for data in (raw[:-1], raw[:-1]+bytes([raw[-1]^1]), raw):
        a=ARM(None)
        a.files["ml/data/dials.dat"]=data
        a.call("studio_load_dials",limit=30000000)
        assert bool(a.word(a.sym["panel_data"]))==(data==raw)
    guard = bytes([0xee])*960
    for i in range(24):
        x,y,w,h=(74,61,260,260) if i<11 else (23,61,224,240) if i<22 else (0,206,720,120)
        a.uc.mem_write(DISPLAY-960,guard*482)
        for xx,yy in ((-1,0),(721-w,0),(0,481-h)):
            a.call("panel_blit",i,xx,yy,limit=3000000)
        assert bytes(a.uc.mem_read(DISPLAY-960,482*960))==guard*482
        a.call("panel_blit",i,x,y,limit=3000000)
        pix=bytes(a.uc.mem_read(DISPLAY-960,482*960))
        for row in range(482):
            line=pix[row*960:(row+1)*960]
            if i<23 and y<row<=y+h:
                assert line[:x]==guard[:x] and line[x+w:]==guard[x+w:],(i,row)
                assert min(line[x:x+w])>=1 and max(line[x:x+w])<128,(i,row)
            else:
                assert line==guard,(i,row)
    if TAG in ("s9","s10","s11","s12","s13","s14","s15"):
        from s9_iris_test import check
        check(a, DISPLAY)
    print("PASS ARM dashboard artwork, all 23 images, malformed files and row canaries")


def test():
    if TAG in ("s8","s9","s10","s11","s12","s13","s14","s15"): test_panels()
    if TAG in ("s4","s5","s6","s7","s8","s9","s10","s11","s12","s13","s14","s15"): test_shelf()
    pack = (CARD/"ML/data/zh_cn.bin").read_bytes()
    arm = ARM(pack)
    arm.call("_load_fonts")
    assert arm.call("rbf_language_available")
    arm.call("menu_init")
    lang = arm.sym["ml_language"]
    entry = arm.sym["language_menu"]
    assert arm.text(arm.word(entry + 20)) == "Language"
    assert arm.word(entry + 24) == lang
    assert arm.text(arm.word(arm.word(entry + 16)+8)) == "Prefs"
    arm.call("select_menu_by_name", arm.put("Prefs"), arm.put("Language", TEMP+64))
    choices = arm.word(entry + 36)
    assert [arm.text(arm.word(choices + i*4)) for i in range(2)] == ["English", "Chinese"]
    print("PASS ARM font loader, Prefs > Language registration and choices")
    _, _, _, count, _, start, _ = struct.unpack_from("<7I", pack)
    for i in range(count):
        k,v = struct.unpack_from("<II", pack, start+i*8)
        expected = pack[v:pack.index(0,v)].decode()
        key = pack[k:pack.index(0,k)].decode()
        assert arm.translate(key) == expected, key
    print("PASS ARM dictionary lookup:",count,"entries")
    assert arm.call("bmp_strlen_clipped", FONT, arm.put("显示语言"), 47) == 3
    assert arm.call("bmp_strlen_clipped", FONT, arm.put("显示语言"), 48) == 6
    checks = PROJECT / "build" / "checks" / "arm"
    checks.mkdir(parents=True, exist_ok=True)
    for i in (1,0,1):
        assert arm.word(lang) == i
        assert arm.translate("Language") == ("显示语言" if i else "Language")
        assert arm.translate("untranslated entry") == "untranslated entry"
        arm.uc.mem_write(DISPLAY,bytes(960*225))
        for j,text in enumerate(("Prefs", "Language", "Customize Menus", "Global Draw", "Zebras")):
            arm.paint(20,8+j*44,text)
        arm.paint(418,52,arm.text(arm.word(choices+i*4)))
        arm.paint(418,140,"ON")
        arm.paint(418,184,"OFF")
        path = checks / ((TAG+"-" if TAG!="zh" else "") + ("arm-zh.png" if i else "arm-en.png"))
        save_frame(path,arm.uc.mem_read(DISPLAY,960*225))
        print("PASS ARM menu text, selection, text widths and drawing:",i)
        arm.call("menu_entry_select", arm.word(entry+16), 3)  # SET in the actual ML event handler
        assert arm.word(lang) == 1 - i
    for setting in (1,0):
        arm.files["ml/settings/magic.cfg"] = f"menu.language = {setting}\n".encode()
        arm.call("config_parse_file",arm.put("ML/SETTINGS/MAGIC.CFG"))
        assert arm.word(lang) == setting
    print("PASS actual SET handler and reloading both language settings from MAGIC.CFG")
    for bad in (None, b"bad", bytes(len(pack)),pack[:-1],pack[:20]+UINT.pack(29)+pack[24:]):
        alt = ARM(bad)
        alt.call("_load_fonts")
        assert not alt.call("rbf_language_available")
        assert alt.translate("Language") == "Language"
    print("PASS English fallback: absent, short, invalid, truncated and misaligned packs")


if __name__ == "__main__":
    test()
