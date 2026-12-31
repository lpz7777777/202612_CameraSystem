"""Apply Studio S13 to a clean S12 tree. S11/S12 builds remain reproducible."""
from pathlib import Path
import shutil

src = Path("src")
root = Path(__file__).resolve().parents[1] / "firmware/s13"
for name in ("lab.inc","pause.inc","lab_loader.inc","lab_errors.inc"):
    shutil.copyfile(root/name, src/name)

def patch(name, *pairs):
    file = src/name
    data = file.read_text()
    for old, new in pairs:
        if data.count(old)!=1:
            raise ValueError((name, old, data.count(old)))
        data = data.replace(old,new)
    file.write_text(data)

patch("module.c", ("void* module_load(char *filename)",
                   '#include "lab_loader.inc"\n\nvoid* module_load(char *filename)'))
patch("mem.h", ("#define MEM_LAB_PIN 16",
                "#define MEM_LAB_CODE 32 /* resident module text */\n#define MEM_LAB_PIN 16"))
patch("mem.c", ("    if (flags & MEM_LAB_PIN)\n    {", """    if (flags & MEM_LAB_CODE)
    {
        /* Same reserve as the pinned stream. Never leave executable code
         * in the shooting pool or SRM after unloading the linker. */
        if (GetFreeMemForAllocateMemory()>size+1024*1024+2048 &&
            GetMaxRegionForAllocateMemory()>size+2048) return 1;
        return -1;
    }
    if (flags & MEM_LAB_PIN)
    {
        if (!needs_dma && GetFreeMemForMalloc()>size+512*1024) return 0;"""),
      ("if (!ptr && !(flags & MEM_LAB) &&", "if (!ptr && !(flags & (MEM_LAB|MEM_LAB_PIN|MEM_LAB_CODE)) &&"),
      ("int GetFreeMemForMalloc()\n{", """int studio_lab_max_region(void) {return GetMaxRegionForAllocateMemory();}

int GetFreeMemForMalloc()
{"""))
patch("panel.inc", ('        else snprintf(text,sizeof(text),"%s",code==23?"LUT OK":code==24?"LUT STOP":code==26?"LUT FULL":"LUT ERR");',
                    '''        else if (code==25) snprintf(text,sizeof(text),"LUT E%02d",count);
        else snprintf(text,sizeof(text),"%s",code==23?"LUT OK":code==24?"LUT STOP":"LUT FULL");'''))
