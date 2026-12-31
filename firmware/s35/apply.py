"""S35. Run after the complete S34 patches, before compiling."""
from pathlib import Path
import shutil,sys,subprocess
assert __debug__
here=Path(__file__).resolve().parent
def edit(name,old,new,n=1):
    p=Path("src")/name
    s=p.read_text()
    assert s.count(old)==n,(name,old)
    p.write_text(s.replace(old,new))
subprocess.run([sys.executable,"-B",here/"cache/apply.py"],check=True)
for a,b in [('storage.h','s35_storage.h'),('heap.inc','h33.inc'),('watch.inc','d5_watch.inc')]:
    shutil.copyfile(here/'probe'/a,'src/'+b)
edit('studio_ram.h','s34','s35',3)
edit('studio_link.inc','S34','S35',2)
edit('rs_console.inc','int ok=id==H34_ITEM ?',"""int ok=id==P35_ITEM ? s35_read(buf,off,n,rs_seq) :
           id==H34_ITEM ?""")
edit('lab.inc','        unsigned t1=get_us_clock();',"""        if (h33_armed && w==5184 && h==3456 && y<h && !j->manual)
            s35_ref(y,rgb);
        unsigned t1=get_us_clock();""")
