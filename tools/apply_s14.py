"""S14. Replace the worker in the fresh S13 tree; leave quick review to Canon."""
from pathlib import Path
import shutil

src=Path("src")
root=Path(__file__).resolve().parents[1]/"firmware/s14"
for name in ("lab.inc","pause.inc","lab_errors.inc","play.inc","lcd.inc","cache.inc","jpeg/jstream.h"):
    shutil.copyfile(root/name, src/Path(name).name)
# The S14 color code was linked with JSTREAM.MO before the S11 file check.
(src/"lab_color.c").unlink()

def drop(name,fragment):
    file=src/name
    s=file.read_text()
    if s.count(fragment)!=1: raise ValueError((name,fragment))
    file.write_text(s.replace(fragment,""))

drop("../platform/Makefile","ML_OBJS += $(BUILD_DIR)/lab_color.o\n")
drop("zebra.c","""    extern void studio_lab_gui(unsigned);
    studio_lab_gui(buf[0]);
""")
