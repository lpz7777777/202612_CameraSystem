"""Layer S38 on a complete S37.1 tree."""
from pathlib import Path
assert __debug__
def edit(name,before,after,n=1):
    p=Path('src')/name
    s=p.read_text()
    assert s.count(before)==n,(name,before)
    p.write_text(s.replace(before,after))

edit('studio_link.inc','\\"build\\":\\"S37.1\\"','\\"build\\":\\"S38\\"',2)


here=Path(__file__).parent
Path("src/s38_trial.inc").write_text((here/'trial.inc').read_text().replace('#include "chart.h"',(here/'chart.h').read_text()))
edit("rs_console.inc",'#include "d5_watch.inc"','#include "d5_watch.inc"\n#include "s38_trial.inc"')
edit("rs_console.inc",'if (id<1 || id>11','if (j38_used) return SL_BUSY;\n        if (id<1 || id>12')
edit("rs_console.inc",'(id==11 &&','((id==11 || id==12) &&')
edit("rs_console.inc",'int ok=(id>=S37_ITEM','int ok=(id>=J38_INFO && id<=J38_JPG) ? j38_read(buf,off,n,id) :\n           (id>=S37_ITEM')
edit("rs_worker.inc",'if (op==10 || op==11)','if (op==10 || op==11 || op==12)')
edit("rs_worker.inc",'if (op==11 && !d5_begin','if (op==12) return j38_start();\n        if (op==11 && !d5_begin')
edit("studio_link_io.inc",'if (cmd!=1 && rs_result==1)','if (cmd!=1 && (j38_used || rs_result==1))')
