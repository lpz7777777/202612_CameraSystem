"""Append FileCache telemetry to a generated 700D.115 S34 source tree."""
from pathlib import Path
import shutil

src = Path('src')
here = Path(__file__).resolve().parent
assert __debug__ and '#define MALLOC_STRUCT_ADDR 0x4b908' in Path('platform/700D.115/consts.h').read_text()
for name, anchor, addition in (
    ('mem.h', 'int studio_owned_stat(unsigned *out);', 'unsigned studio_cache_counts(void);'),
    ('mem.c', '#include "heap_owned.inc"', '#include "cache_counts.inc"'),
):
    p = src / name
    s = p.read_text()
    assert s.count(anchor) == 1 and addition not in s
    p.write_text(s.replace(anchor, anchor + '\n' + addition))
shutil.copyfile(here/'cache_counts.inc', src/'cache_counts.inc')
