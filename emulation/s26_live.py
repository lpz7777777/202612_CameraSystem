#!/usr/bin/env python3
"""S26 Live View strip, controls and native cropmarks on disposable FAT images.

From project WSL after building S26, source ~/ml700d-work/env.sh and run
  python3 -Bu emulation/s26_live.py --case finder compare
  python3 -Bu emulation/s26_live.py --case compact guides
All cases use the unmodified release except compare, where the S16 harness
injects a private 720x480 source and a mock scanout into a temporary tree.
No physical card or camera is accessed. Each boot uses a separate image.
"""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import tempfile
import time
from unittest.mock import patch

import run
from s10_write_test import WORK, layout, observe, virtual_body
import s16_live_test as test
from studio_check import require, rgb

ACCENT=bytes((213,182,0))
BASE=("raw_iso","raw_shutter","raw_aperture","raw_picstyle","wbs_ba","wbs_gm","ae")
STATUS=("film_lv_requested","studio_lv_applied","studio_film_busy","film_lv_hide",
        "film_lv_base","film_nav_held","studio_film_verified")
OVERLAY=("focus_peaking","zebra_draw","hist_draw","global_draw","crop_enabled")
GUIDES=("ZPORTRT.BMP","ZSAFE.BMP","ZSCOPE.BMP","ZTHIRDS.BMP")


def symbols(tree,payload):
    fields=layout(payload,tree)
    from elftools.elf.elffile import ELFFile
    with (tree/"platform/700D.115/build/magiclantern").open("rb") as elf:
        syms=ELFFile(elf).get_section_by_name(".symtab")
        for name in STATUS+OVERLAY+("crop_index","cropmark_names","num_cropmarks",
                                    "cropmarks","cropmark_cache_dirty","studio_lv_hold","studio_lv_ui"):
            item=syms.get_symbol_by_name(name)[0]
            fields[name]=(item["st_value"],item["st_size"])
    return fields


@contextmanager
def hold_key(k,ms):
    # Preserve the ordinary 100-ms press for all keys except this hold.
    old=run.press
    def press(proc,key,delay=.65):
        if key==k:
            run.send(proc,f"sendkey {key} {ms}")
            time.sleep(delay)
        else:
            old(proc,key,delay)
    with patch.object(run,"press",press):
        yield


def chooser(folder,out,fields,case):
    def mark(pic):
        return rgb(pic,60,55)==ACCENT
    def check_stock(index):
        values=read(*STATUS)
        require(values["film_lv_requested"]==index and values["studio_lv_applied"]==index
                and values["studio_film_busy"]==2 and not values["studio_film_verified"],
                f"未正确预览 {index} {values}")
        return values

    with observe(folder,out,fields,case) as (key,snap,read):
        pref=read("studio_lv_hold","studio_lv_ui",*OVERLAY)
        print(case,pref,flush=True)
        compact=case=="compact"
        require(pref["studio_lv_hold"]==(3 if compact else 1) and
                pref["studio_lv_ui"]==int(not compact),"选片设置")
        key("l",2.2)
        start=read(*BASE)
        key("spc",.75)
        require(not mark(snap("short")),"SET 短按误进选片")
        with hold_key("spc",900):
            key("spc",1.6)
        require(mark(snap("long"))!=compact,"SET 长按设置不符")
        key("spc-bracket_right" if compact else "bracket_right",1.3)
        check_stock(1)
        for i in range(2,7):
            key("bracket_right",.12)
        time.sleep(1.3)
        check_stock(6)
        current=snap("C200")
        require(mark(current) and (rgb(current,369,390)==ACCENT)==(not compact),"选片条")
        selected=read(*BASE)
        require(all(start[k]==selected[k] for k in ("raw_iso","raw_aperture","raw_shutter","ae")),
                "换卷改变曝光")
        if case=="compare":
            v=read("studio_lv_shown","slv_ready","qt_bad","qt_source","qt_committed")
            require(v["studio_lv_shown"]==v["slv_ready"]==6 and
                    v["qt_source"]!=v["qt_committed"] and not v["qt_bad"],"LV+ 未生效")
        with hold_key("left",1400):
            key("left",.45)
        require(check_stock(6)["film_lv_base"] and read(*BASE)==selected,"查看基础图期间改变了配方")
        require(mark(snap("held")),"基础图丢失信息条")
        if case=="compare":
            v=read("studio_lv_shown","slv_ready","qt_bad","qt_source","qt_committed")
            require(not v["studio_lv_shown"] and not v["slv_ready"] and
                    v["qt_source"]==v["qt_committed"]!=0 and not v["qt_bad"],"比较时仍挂接滤镜")
        time.sleep(2.2)
        restored=check_stock(6)
        require(not restored["film_lv_base"] and not restored["film_nav_held"] and
                read(*BASE)==selected,"松开比较键状态未恢复")
        if case=="compare":
            v=read("studio_lv_shown","slv_ready","qt_bad","qt_source","qt_committed")
            require(v["studio_lv_shown"]==v["slv_ready"]==6 and v["qt_source"]!=v["qt_committed"]
                    and not v["qt_bad"],"比较退出后滤镜未恢复")
        key("right",1.0)
        hidden=snap("hidden")
        hide=check_stock(6)
        require(not mark(hidden) and hide["film_lv_hide"]==1 and
                read(*BASE)==selected,f"隐藏干扰取景 {hide}")
        require(rgb(hidden,60,55)==rgb(hidden,360,240)==rgb(hidden,369,390),"纯净画面残影")
        key("right")
        require(mark(snap("shown")) and not check_stock(6)["film_lv_hide"],"无法恢复选片条")
        key("right")
        key("bracket_right",1.1)
        require(mark(snap("Superia")) and not check_stock(7)["film_lv_hide"],"隐藏后转动拨轮")
        key("m",1.8)
        require(not mark(snap("undo")) and read(*BASE)==start,"取消后未恢复参数")
        key("spc-bracket_right",1.6)
        check_stock(1)
        key("shift",2)
        require(not mark(snap("half")) and not read("studio_film_busy")["studio_film_busy"],
                "半按未释放取景")
        require(read(*BASE)==start,"半按后未恢复参数")
        require(read(*pref)==pref,"操作改写了用户设置")
        key("l",1.8)
    print("PASS",case,"tap, hold, burst dial, comparison, clean, undo, half-press, unchanged exposure and overlays")


def guide(folder,out,fields,index):
    name=GUIDES[index-5]
    with observe(folder,out,fields,name[:-4]) as (key,snap,read):
        key("l",2.4)
        state=read("crop_index","crop_enabled","num_cropmarks","cropmark_names")
        names=state.pop("cropmark_names").to_bytes(135,"little")
        order=[names[p:p+15].rstrip(b"\0").decode().upper() for p in range(0,135,15)]
        require(state["num_cropmarks"]==9 and order[index]==name and
                state["crop_index"]==index and state["crop_enabled"]==1,"构图文件顺序或配置")
        for _ in range(6):
            ready=read("cropmarks","cropmark_cache_dirty")
            if ready["cropmarks"] and not ready["cropmark_cache_dirty"]:
                break
            key("i",1.85)
        else:
            raise RuntimeError("Native cropmark cache was never ready")
        pic=snap("overlay")
        # Inspect the double axes, frame corners or letterbox matte itself.
        if index==7:
            require(rgb(pic,101,65)!=rgb(pic,101,110) and rgb(pic,101,396)!=rgb(pic,101,355),
                    "宽屏上下遮幅缺失")
        else:
            reference={5:(168,13),6:(72,60),8:(240,160)}[index]
            require(any(rgb(pic,reference[0]+dx,reference[1]+dy)==ACCENT
                        for dx in range(-2,3) for dy in range(-2,3)), "构图线角标")
        key("l",2)
    print("PASS native overlay",name,"index",index,flush=True)


def check(src,release,out,case,index=None):
    with tempfile.TemporaryDirectory(prefix="s26-live-",dir=WORK) as tmp:
        work=Path(tmp)
        if case=="compare":
            tree=work/"tree"
            shutil.copytree(src,tree)
            payload,extra=test.build(tree,work,"regular",True)
            fields=symbols(tree,payload)
            fields.update(extra)
        else:
            payload=work/"payload"
            shutil.copytree(release,payload)
            fields=symbols(src,payload)
        if case in ("compact","guides"):
            cfg=payload/"ML/SETTINGS/MAGIC.CFG"
            cfg.parent.mkdir(exist_ok=True)
            cfg.write_text("studio.lv.delay = 3\nstudio.lv.hud = 0\n" if case=="compact" else
                f"crop.enable = 1\ncrop.index = {index}\nglobal.draw = 3\nzebra.draw = 0\nhist.draw = 0\n")
        with virtual_body(payload) as folder:
            if index is not None:
                guide(folder,out,fields,index)
            else:
                chooser(folder,out,fields,case)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case",nargs="+",choices=("finder","compare","compact","guides"),default=["finder"])
    args=parser.parse_args()
    src=Path((WORK/"s26.path").read_text().strip())
    release=run.BUILDS["s26"]
    require((src/"platform/700D.115/build/autoexec.bin").read_bytes()==(release/"autoexec.bin").read_bytes(),
            "Mismatched S26 executable")
    libs=run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio:"+os.environ.get("LD_LIBRARY_PATH",""),
                      SDL_AUDIODRIVER="dummy",QEMU_AUDIO_DRV="none")
    out=Path(tempfile.mkdtemp(prefix="s26-finder-",dir=run.PROJECT/"private/emulation"))
    print(out,"release",src,flush=True)
    for case in args.case:
        if case=="guides":
            for i in range(5,9):
                check(src,release,out,case,i)
        else:
            check(src,release,out,case)

if __name__=="__main__":
    main()
