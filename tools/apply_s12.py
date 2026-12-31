"""Extend a fresh S11 source tree. Keep the S11 release reproducible."""
from pathlib import Path
import shutil
src=Path("src")
root=Path(__file__).resolve().parents[1]/"firmware/s12"
for name in ("lab.inc","lab_shot.inc","play.inc","pause.inc","jpeg/jstream.h","color/resume.h"):
    shutil.copyfile(root/name,src/Path(name).name)
(src/"lab_color.c").write_text('#pragma GCC optimize ("O2")\n'+(root/"color/color.c").read_text())

def change(name,*edits):
    p=src/name
    text=p.read_text()
    for a,b in edits:
        if text.count(a)!=1:raise ValueError(f"{name}: {a!r} count {text.count(a)}")
        text=text.replace(a,b)
    p.write_text(text)

change("mem.h",("#define MEM_LAB       8","#define MEM_LAB_PIN 16 /* non-photo heap only for resumable streams */\n#define MEM_LAB       8"))
change("mem.c",("    if (flags & MEM_LAB)\n    {","""    if (flags & MEM_LAB_PIN)
    {
        /* The 700D has a small ordinary heap. Keep Canon headroom even
         * while the codec state survives a change of GUI mode. */
        if (GetFreeMemForAllocateMemory()>size+1024*1024+2048 &&
            GetMaxRegionForAllocateMemory()>size+2048) return 1;
        return -1;
    }
    if (flags & MEM_LAB)
    {"""))
change("fio-ml.c",("    available_cards[CARD_B].file_number = buf[0];","""    available_cards[CARD_B].file_number = buf[0];
    extern void studio_lab_number(unsigned,unsigned);
    studio_lab_number(buf[0],available_cards[CARD_B].folder_number);"""))
change("gui-common.c",("    extern int studio_pop_event(struct event *);","""    extern int studio_lab_play_event(struct event *);
    if (!studio_lab_play_event(event)) return 0;
    extern int studio_pop_event(struct event *);"""))
change("panel.inc",('        char text[20];\n        if (d->lab==1)', '''        char text[20];
        int count=(unsigned)d->lab>>8,code=d->lab&255;
        if (code==1)'''),
       ('else if (d->lab<=22) snprintf(text,sizeof(text),"LUT %d%%",(d->lab-2)*5);','''else if (code<=22)
        {
            if (count>1) snprintf(text,sizeof(text),"%d%% +%d",(code-2)*5,count-1);
            else snprintf(text,sizeof(text),"LUT %d%%",(code-2)*5);
        }'''),
       ('d->lab==23?"LUT OK":d->lab==24?"LUT STOP":"LUT ERR"','code==23?"LUT OK":code==24?"LUT STOP":code==26?"LUT FULL":"LUT ERR"'),
       ('d->lab==25?COLOR_ORANGE:', 'code>=25?COLOR_ORANGE:'))
