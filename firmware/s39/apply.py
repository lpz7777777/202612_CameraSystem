"""Layer S39 on a complete S38.1 tree."""
from pathlib import Path
assert __debug__
def edit(name,before,after,n=1):
    p=Path('src')/name
    s=p.read_text()
    assert s.count(before)==n,(name,before)
    p.write_text(s.replace(before,after))

edit('studio_link.inc','\\"build\\":\\"S38.1\\"','\\"build\\":\\"S39\\"',2)



here=Path(__file__).parent
orig=(here.parent/'s38a/trial.inc').read_text().replace('#include "../s38/chart.h"',(here.parent/'s38/chart.h').read_text())
edit("s38_trial.inc",orig,(here/'trial.inc').read_text().replace('#include "s39_band.h"',(here/'band.h').read_text()))
edit("lab.inc","} lab_jpeg;", "    void (*band39)(void *);\n} lab_jpeg;")
edit("lab.inc","    #undef BIND_JPEG",'    lab_jpeg.band39=(void (*)(void *))module_get_symbol(handle,"s39_run");\n    #undef BIND_JPEG')
edit("rs_console.inc","(id!=S37_JPG && id!=S37_CR2)", "(id!=S37_JPG && id!=S37_CR2 && !(id>=J38_INFO && id<=J38_JPG))")
