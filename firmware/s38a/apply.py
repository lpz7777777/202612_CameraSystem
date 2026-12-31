"""Layer S38.1 on a complete S38 tree."""
from pathlib import Path
assert __debug__
def edit(name,before,after,n=1):
    p=Path('src')/name
    s=p.read_text()
    assert s.count(before)==n,(name,before)
    p.write_text(s.replace(before,after))

edit('studio_link.inc','\\"build\\":\\"S38\\"','\\"build\\":\\"S38.1\\"',2)



here=Path(__file__).parent
header=(here.parent/'s38/chart.h').read_text()
old=(here.parent/'s38/trial.inc').read_text().replace('#include "chart.h"',header)
new=(here/'trial.inc').read_text().replace('#include "../s38/chart.h"',header)
edit("s38_trial.inc",old,new)
