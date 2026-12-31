"""Small follow-up to the released S35. Passive diagnostics only."""
from pathlib import Path
assert __debug__
here=Path(__file__).resolve().parent
def change(name,old,new,n=1):
    p=Path("src")/name
    s=p.read_text()
    assert s.count(old)==n,(name,old)
    p.write_text(s.replace(old,new))
change("studio_link.inc","S35","S35.1",2)
change("lab.inc","if (h33_armed && w==5184","if (h33_armed && studio_tables && p35.seq==h33_armed && w==5184")
change("h33.inc","!h33.file || y<104u","!h33.file || !(p35.mask[0]|p35.mask[1]|p35.mask[2]) || y<104u")
w=Path("src/d5_watch.inc")
assert w.read_bytes()==(here.parent/"s35/probe/watch.inc").read_bytes()
change(w.name,"st35.active_tick=0;","st35.pending=st35.active_tick=0;")
a=w.read_text()
start=a.index("        unsigned slot=(p35.flags")
end=a.index("    }",start)
change(w.name,a[start:end],(here/"window.inc").read_text())
change(w.name,"    if (p35.seq==seq && d5_epoch==sl_epoch && d5.reason==1)","    if (p35.seq==seq && d5_epoch==sl_epoch && d5.reason==1 && (p35.mask[0]|p35.mask[1]|p35.mask[2]))")
change(w.name,"    if (dec && st35.src[2]!=a)", """    if (slot==1 && (!st35.src[0] || a-st35.src[0]!=17915904u)) {p35.fail|=16;return;}
    if (dec && st35.src[2]!=a)""")
