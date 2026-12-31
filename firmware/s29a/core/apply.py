"""Apply S29.1 only to a new, patched S28 build tree."""
from pathlib import Path
import shutil
root=Path(__file__).resolve().parents[1]
def inject(name,old,new):
    path=Path("src")/name
    src=path.read_bytes()
    if src.count(old.encode())!=1: raise SystemExit("unexpected anchor "+name+" "+old)
    path.write_bytes(src.replace(old.encode(),new.encode()))

for file in sorted((root/"overlay").glob("*/*")):
    if not file.is_file() or file.suffix not in (".inc",".h"): continue
    if not (root.parent/"s28"/"src"/file.relative_to(root/"overlay")).is_file():
        raise SystemExit("unknown overlay "+str(file))
    shutil.copyfile(file,Path("src")/file.name)
for file in (root/"core").glob("*.inc"):
    shutil.copyfile(file,Path("src")/file.name)
anchor='volatile unsigned studio_rt_live_bytes,studio_rt_spare_bytes;'
inject("mem.c",anchor,anchor+'\n#include "jp_memory.inc"')
for op,count,pool in [("++","allocations","allocs"),("--","releases","frees")]:
    anchor="allocators[allocator_index].num_blocks"+op+";"
    inject("mem.c",anchor,anchor+f"\n    jp_{count}++; if (allocator_index>=2) jp_pool_{pool}++;")
anchor='#include "runtime.inc"'
inject("menu.c",anchor,anchor+'\n#include "jp_snapshot.inc"')
inject("rt_log.inc"," lcd=%d"," play=%d/%d/%d/%d lcd=%d")
inject("rt_log.inc","studio_rt_denied,studio_rt_epoch","studio_rt_denied,studio_lab_play_drops,studio_lab_play_resumes,studio_lab_play_refused,studio_lab_play_bytes,studio_rt_epoch")
