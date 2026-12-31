"""Layer S37.1 on a complete S37 tree."""
from pathlib import Path
assert __debug__
def edit(name,before,after,n=1):
    p=Path('src')/name
    s=p.read_text()
    assert s.count(before)==n,(name,before)
    p.write_text(s.replace(before,after))

edit('studio_link.inc','\\"build\\":\\"S37\\"','\\"build\\":\\"S37.1\\"',2)
edit('s35_storage.h','    } report;', '''        unsigned carry37[256];
    } report;''')
edit('s35_storage.h','bytes[3392]','bytes[3648]')
edit('s35_storage.h','==13568','==14592')
