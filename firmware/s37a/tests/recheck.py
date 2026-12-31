"""Repeat one complete virtual handoff in isolation. Preserve first-run logs."""
import json,subprocess,sys,time
from pathlib import Path
from body import OUTPUT,ROOT,Release
assert __debug__
release=Release("s37a")
release.check()
p=OUTPUT/"suite"/release.core[:12]
s=json.loads((p/"summary.json").read_text())
assert s["autoexec"]==release.core
assert s["tests"]["handoff"]["status"]==1
assert '未能切换到拍照 M 档' in (p/'handoff.log').read_text()
t=time.monotonic()
with (p/'handoff-repeat.log').open('w') as log:
    subprocess.run([sys.executable,'-Bu',Path(__file__).with_name('virtual.py'),'handoff'],
                   cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,check=True)
release.check()
assert release.core==s['autoexec']
(p/'handoff-repeat.json').write_text(json.dumps(dict(autoexec=release.core,status=0,elapsed=time.monotonic()-t)))
print('PASS separate virtual handoff',release.core)
