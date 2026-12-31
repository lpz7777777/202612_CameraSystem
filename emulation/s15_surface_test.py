"""Exercise S15 dirty-cell transactions and asset lifetimes on ARM.

WSL: source ~/ml700d-work/env.sh
     python3 -B emulation/s15_surface_test.py
The test-only shim on a private build exposes the C damage classifier.
No writes to the release, shared WSL source tree or card.
"""
from pathlib import Path
from unittest.mock import patch
import argparse
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
WORK=Path.home()/"ml700d-work"
sys.path.insert(0,str(ROOT/"tools"))
with patch.object(sys,"argv",["arm_test.py","--s15"]):
    import arm_test as arm


class Display(arm.ARM):
    def __init__(self):
        super().__init__((arm.CARD/"ML/data/zh_cn.bin").read_bytes())
        self.allocations={}
        for key in ("AcquireRecursiveLock","ReleaseRecursiveLock"):
            address=self.sym[key]
            self.uc.hook_add(arm.UC_HOOK_CODE,self.shim,key,address,address)
        for fname in ("shelf.dat","dials.dat"):
            self.files["ml/data/"+fname]=(arm.CARD/"ML/data"/fname).read_bytes()
        self.call("_load_fonts",limit=60_000_000)
        self.uc.mem_write(self.sym["menu_sem"],arm.UINT.pack(123))

    def text(self,addr):
        return bytes(self.uc.mem_read(addr,1024)).split(b"\x00")[0].decode("latin-1")

    def shim(self,uc,address,size,name):
        a,b,c,d=[uc.reg_read(r) for r in arm.REGS]
        if name=="vsnprintf":
            fmt=self.text(c)
            args=[]
            for code in re.findall(r"%(?:0?\d+)?([dsu])",fmt.replace("%%","")):
                val=self.word(d+4*len(args))
                if code=="d" and val>=2**31: val-=2**32
                args.append(self.text(val) if code=="s" else val)
            value=(fmt%tuple(args)).encode("latin-1")
            uc.mem_write(a,value[:b-1]+b"\0")
            uc.reg_write(arm.UC_ARM_REG_R0,len(value))
            uc.reg_write(arm.UC_ARM_REG_PC,uc.reg_read(arm.UC_ARM_REG_LR))
            return
        if name=="__mem_malloc":
            self.allocations[self.heap]=a
            # This test has several forced reloads. Extend the fake arena
            # away from the ROM, stack, image and LCD pages.
            ptr=self.heap
            self.heap+=(a+7)&~7
            assert self.heap<0x4c0000
            uc.reg_write(arm.UC_ARM_REG_R0,ptr)
            uc.reg_write(arm.UC_ARM_REG_PC,uc.reg_read(arm.UC_ARM_REG_LR))
            return
        if name=="__mem_free" and a in self.allocations:
            uc.mem_write(a,b"\xcd"*self.allocations.pop(a))
        super().shim(uc,address,size,name)

    def sample(self,theme,lang):
        d=arm.TEMP+8192
        last=d+256
        fields="mode tv av iso ae wb kelvin af mm battery lens shots quality lang film theme focus_mode lab".split()
        data=dict(zip(fields,(3,88,35,100,0,0,5500,1,18,3,1,9934,0x70000,lang,"Original",theme,0,0)))
        names=("Original","Kodak Gold 200","Fuji C200","Checking","Adjusted","Fuji Superia X-TRA 400")
        texts={s:self.put(s,d+1024+128*i) for i,s in enumerate(names)}
        self.uc.mem_write(self.sym["ml_language"],arm.UINT.pack(lang))
        def write():
            self.uc.mem_write(d,struct.pack("<18i",*(texts[data[k]] if k=="film" else data[k] for k in fields)))
        def frame():
            return bytes(self.uc.mem_read(arm.DISPLAY,960*480))
        write()
        self.call("panel_render",d,0,1,limit=20_000_000)
        changes=(
            dict(lab=1),dict(lab=(34<<8)+2),dict(lab=22),dict(lab=23),dict(lab=(65<<8)+25),
            dict(lab=0),dict(shots=1),dict(shots=99999),dict(shots=-1),dict(battery=1),
            dict(battery=0),dict(battery=3,shots=1,lab=12),dict(af=0,lab=0,mm=135),
            dict(film=names[1]),dict(film=names[2]),dict(film=names[3]),dict(film=names[4]),
            dict(film=names[5]),dict(quality=0x10000,wb=1,mm=28,battery=0,lab=1),
            dict(film=names[0],lab=0,battery=3,shots=285,wb=0,mm=59),
            dict(mm=0,lens=0,af=1,quality=0x60000),dict(lab=25,wb=9,kelvin=10000),
            dict(lab=0,mm=18,focus_mode=2,lens=1,af=1,tv=100,av=56,iso=400,ae=-8))
        for sample in changes:
            self.uc.mem_write(last,bytes(self.uc.mem_read(d,72)))
            data.update(sample)
            write()
            old=frame()
            mask=self.call("s15_dirty_test",d,last)
            assert mask
            self.call("panel_render",d,mask,0,limit=20_000_000)
            result=frame()
            self.call("panel_render",d,0,1,limit=20_000_000)
            reference=frame()
            visible=bytearray(old)
            for bit in range(10):
                if mask&(1<<bit):
                    r=self.sym["panel_cells"]+8*(10*(theme-1)+bit)
                    x,y,w,h=struct.unpack("<hhhh",self.uc.mem_read(r,8))
                    assert w and h
                    for row in range(y,y+h):
                        i=row*960+x
                        visible[i:i+w]=result[i:i+w]
            for name,actual in (("shadow",result),("presented",visible)):
                if actual!=reference:
                    diff=[(n%960,n//960) for n,(a,b) in enumerate(zip(actual,reference)) if a!=b]
                    raise AssertionError((name,theme,lang,sample,mask,len(diff),diff[:8],diff[-8:]))
        print("PASS", "ACE"[theme-1], "zh" if lang else "en",len(changes),"pixel-equivalent partial commits")

    def trim(self,theme):
        cards=self.sym["panel_art"]
        old=self.word(cards+4*theme) if theme else 0
        before=sum(self.allocations.values())
        self.uc.mem_write(self.sym["studio_dash_theme"],arm.UINT.pack(theme))
        self.uc.mem_write(self.sym["menu_shown"],arm.UINT.pack(1))
        self.call("studio_trim_graphics")
        assert before==sum(self.allocations.values()),"discarded an active menu"
        self.uc.mem_write(self.sym["menu_shown"],arm.UINT.pack(0))
        self.call("studio_trim_graphics")
        freed=before-sum(self.allocations.values())
        assert self.word(self.sym["roll_data"])==0
        for n in (1,2,3):
            assert self.word(cards+4*n)==(old if n==theme else 0)
        assert self.word(self.sym["panel_data"])
        expected=451136+589237-101550-(0,241508,212909,33270)[theme]
        assert freed==expected,(freed,expected)
        self.call("studio_trim_graphics")
        # Corrupt only the last byte. Failed loads must free all scratch
        # space and retain selected pointers from the original good file.
        for name,fn in (("shelf","studio_load_rolls"),("dials","studio_load_dials")):
            saved=self.heap
            key="ml/data/"+name+".dat"
            original=self.files[key]
            self.files[key]=original[:-1]+bytes([original[-1]^1])
            self.call(fn,limit=30_000_000)
            assert sum(self.allocations.values())==before-freed
            assert self.word(self.sym["roll_data"])==0
            for n in (1,2,3):
                assert self.word(cards+4*n)==(old if n==theme else 0)
            self.files[key]=original
            self.heap=saved
        self.call("studio_load_rolls",limit=30_000_000)
        self.call("studio_load_dials",limit=30_000_000)
        assert self.word(self.sym["roll_data"]) and all(self.word(cards+4*n) for n in (1,2,3))
        assert before==sum(self.allocations.values())
        print("PASS reclaim","-ACE"[theme],freed,"bytes; preserve, repeat, corrupt, reload")


def menu(build, screens):
    from s9_menu_test import QuickBody, GOLD, check_quick
    from s4_reboot import virtual_body, boot
    from s5_check import check_markers
    import run
    libs=run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",
                      QEMU_AUDIO_DRV="none",SDL_AUDIODRIVER="dummy")
    screens.mkdir()
    with virtual_body(build) as folder:
        with boot(folder,screens,"4") as (key,snap,_):
            body=QuickBody(key,snap)
            body.expect("01-start","A")
            body.quick("02-home",0)
            key("right",1.4)
            check_markers(snap("03-shelf"),GOLD,0,0,11)
            key("bracket_right",.72)
            check_markers(snap("04-next"),GOLD,0,1,11)
            body.close("05-exit","A")
            print("PASS film after trimming")
    check_quick(build,screens)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree",type=Path)
    parser.add_argument("--menu",action="store_true",help="Also run virtual 700D shelf and picker tests after trimming")
    options=parser.parse_args()
    source=options.tree or Path((WORK/"s15.path").read_text().strip())
    with tempfile.TemporaryDirectory(prefix="s15-graphics-",dir=WORK) as tmp:
        tree=Path(tmp)/"src-copy"
        shutil.copytree(source,tree)
        dashboard=tree/"src/dashboard.inc"
        if options.menu:
            text=dashboard.read_text()
            assert text.count("    dash_prepare();")==1
            dashboard.write_text(text.replace("    dash_prepare();","""    static int trimmed;
    if (!trimmed) {
        extern void studio_trim_graphics(void);
        studio_trim_graphics();
        trimmed=1;
    }
    dash_prepare();"""))
        with dashboard.open("a") as fp:
            fp.write("""
unsigned s15_dirty_test(struct dash_data *d,struct dash_data *last)
{
    return panel_dirty(d,last) | (d->tv!=last->tv) | ((d->av!=last->av)<<1) |
           ((d->iso!=last->iso)<<2) | ((d->ae!=last->ae)<<3);
}
""")
        arm.DIR=tree/"platform/700D.115/build"
        arm.CARD=arm.DIR/"zip"
        with (tree/"test.log").open("w") as fp:
            subprocess.run(["make","-j6","CONFIG_QEMU=n","VERSION=700D.115-S15TEST",
                            f"ARM_BINPATH={os.environ['ARM_BINPATH']}","build/autoexec.bin","build/700D_115.sym"],
                           cwd=arm.DIR.parent,stdout=fp,check=True)
        shutil.copyfile(arm.DIR/"autoexec.bin",arm.CARD/"autoexec.bin")
        shutil.copyfile(arm.DIR/"700D_115.sym",arm.CARD/"ML/modules/700D_115.sym")
        for theme in range(4):
            panel=Display()
            panel.trim(theme)
            if theme:
                for lang in (0,1): panel.sample(theme,lang)
        if options.menu:
            menu(arm.CARD,tree/"screens")


if __name__=="__main__":
    main()
