#!/usr/bin/env python3
"""Check the entire card's photo headers, pagination and cancellation.

The small disposable FAT16 image holds copies of only the first 64 KiB
of each old JPEG. No pixels are extracted or cached on the physical card.
Single-photo viewing of a truncated file must fall back to its thumbnail.
"""
import json, os, shutil, tempfile, time
from pathlib import Path
from s16_gallery import q, disk, WORK, ELFFile

def main():
    root=q.run.PROJECT
    libs=q.run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",QEMU_AUDIO_DRV="none",SDL_AUDIODRIVER="dummy")
    arm=Path((WORK/"s16.path").read_text().strip())/"platform/700D.115/build"
    rel=q.run.BUILDS["s16"]
    assert (arm/"autoexec.bin").read_bytes()==(rel/"autoexec.bin").read_bytes()
    with (arm/"magiclantern").open("rb") as fp:
        syms=ELFFile(fp).get_section_by_name(".symtab")
        fields={k:(syms.get_symbol_by_name(k)[0]["st_value"],4) for k in
                "pview_count lab_viewing pview_pos pv_zoom pv_kind pv_tiles pv_presented pv_ticket pv_request pview_fallbacks".split()}
    images=[r for r in json.loads((root/"private/organization/s16-photo-backup.json").read_text(encoding="utf-8-sig"))
            if r["Path"].endswith(".JPG")]
    assert len(images)==110
    with q.virtual_body(rel) as folder:
        base=folder/"DCIM/100CANON"
        base.mkdir(parents=True)
        for r in images:
            f=root/r["Backup"].replace("\\","/")
            with f.open("rb") as stream: header=stream.read(65536)
            (base/f.name).write_bytes(header)
        disk(folder,"mcopy","-so",base.parent,"::")
        shutil.copytree(root/"private/settings/s16",folder/"SETTINGS")
        disk(folder,"mcopy","-so",folder/"SETTINGS","::ML")
        with q.observe(folder,folder,fields,"history") as (key,snap,read):
            def wait(cond):
                for _ in range(60):
                    state=read(*fields)
                    if cond(state) and state["pv_ticket"]==state["pv_request"]:return state
                    time.sleep(.18)
                raise AssertionError(state)
            key("9",5.5)
            key("p",1.25)
            first=wait(lambda s:s["pview_count"]==110 and s["pv_presented"] and s["pv_kind"]==1)
            time.sleep(1)
            assert read("pview_fallbacks")["pview_fallbacks"]==1
            key("q",.8)
            hits=first["pv_tiles"]
            for page in range(13):
                row=page*9
                if page:
                    for step in range(3):
                        key("down",.24)
                got=wait(lambda s:s["pview_pos"]==row and s["pv_zoom"]==0xffffffff and
                         s["pv_tiles"]==hits+min(row+9,110))
                print(row,got["pv_tiles"])
            key("right",.28)
            key("right",.85)
            wait(lambda s:s["pview_pos"]==0 and s["pv_tiles"]==hits+119)
            key("spc",.6)
            for _ in range(4):key("bracket_right",.16)
            key("m",1.4)
            assert not read("lab_viewing")["lab_viewing"]
        export=folder/"check"
        export.mkdir()
        disk(folder,"mcopy","-s","::DCIM",export)
        disk(folder,"mcopy","-s","::ML/FILM",export)
        assert all((export/"DCIM/100CANON"/p.name).read_bytes()==p.read_bytes() for p in base.iterdir())
        assert not list((export/"FILM").rglob("PV*.BIN"))
        print((export/"FILM/VIEW.LOG").read_text())
        print("PASS all 110 IFD1 thumbnails, 13 pages, wrap, cancellation, truncated JPEG fallback, no DCIM changes")
if __name__=="__main__":main()
