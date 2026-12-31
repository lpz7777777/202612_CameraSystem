"""Install the fixed-purpose Studio Link handler in a fresh 700D.115 tree."""
from pathlib import Path
import json,shutil
root=Path(__file__).resolve().parent
assert Path('platform/700D.115/internals.h').is_file()
for part in ('update','ptp'):
    for inc in sorted((root/part).glob('*.inc')):
        dest=Path('src')/inc.name
        if dest.exists():raise SystemExit('unexpected file: '+str(dest))
        shutil.copyfile(inc,dest)
paths=json.loads((root/'files.json').read_text())
assert '1019' not in paths and len(set(p.lower() for p in paths.values()))==len(paths)
for k,f in paths.items():
    assert 1000<=int(k)<1064 and f in [x[66:] for x in (root.parent/'s29a/release.sha256').read_text().splitlines()]
Path('src/sl_paths.inc').write_text(''.join(f'[{int(k)-1000}]="B:/{v}",\n' for k,v in paths.items()))
# Reuse the upstream, public-domain LZMA implementation for package integrity.
# The ML build is freestanding; compile the unmodified implementation separately.
vendor=Path('modules/raw_video/mlv_rec/lzma')
for name in ['Sha256.h','RotateDefs.h','Types.h','Sha256.c']:
    p=Path('src/slhash')/name
    p.parent.mkdir(exist_ok=True)
    shutil.copyfile(vendor/name,p)
def inject(name,anchor,new):
    p=Path(name)
    s=p.read_bytes()
    if s.count(anchor.encode())!=1:raise SystemExit('unexpected source '+anchor)
    p.write_bytes(s.replace(anchor.encode(),new.encode()))
a='#include "jp_snapshot.inc"'
inject('src/menu.c',a,a+'''
static volatile int sl_set_key;
#include "studio_update.inc"
#include "studio_link.inc"
''')
a='menu_entry_select( menu, 3 ); // "SET" select'
inject('src/menu.c',a,'''sl_set_key = !IS_FAKE(event) ? get_current_task_id() : 0;
            '''+a+'''
            sl_set_key = 0;''')
a='menu_add("Debug", studio_perf, COUNT(studio_perf));'
inject('src/menu.c',a,a+'''
    menu_add("Debug", studio_link_menu, COUNT(studio_link_menu));
    menu_add("Debug", sl_update_menu, COUNT(sl_update_menu));''')
# An independent source unit avoids leaking the SHA macros into ML.
Path('src/sl_digest.c').write_text('#include "slhash/Sha256.c"\n')
inject('Makefile.globals','ifeq ($(CONFIG_PTP),y)','ML_OBJS += $(BUILD_DIR)/sl_digest.o\nifeq ($(CONFIG_PTP),y)')

