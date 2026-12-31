"""Attach the read-only 700D.115 snapshot to a freshly generated S33 tree."""
from pathlib import Path
import shutil

here = Path(__file__).resolve().parent
src = Path('src')
assert __debug__ and 'CONFIG_MALLOC_STRUCT_V2' in Path('platform/700D.115/internals.h').read_text()
assert '#define MALLOC_STRUCT_ADDR 0x4b908' in Path('platform/700D.115/consts.h').read_text()

def append_after(file, anchor, line):
    p = src/file
    text = p.read_text()
    if text.count(anchor) != 1 or line in text:
        raise ValueError(file)
    p.write_text(text.replace(anchor, anchor + '\n' + line))

append_after('mem.h', 'int studio_heap_stat(unsigned *out);', 'int studio_owned_stat(unsigned *out);')
append_after('mem.c', '#include "heap_status.inc"', '#include "heap_owned.inc"')
shutil.copyfile(here/'heap_owned.inc', src/'heap_owned.inc')
