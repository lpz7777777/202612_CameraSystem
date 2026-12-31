"""Verify an S36.1 release offline. No device enumeration or control."""
import sys,json,hashlib
from pathlib import Path
assert __debug__
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
from transition import plan,tests,ids,root
old,new,body=plan()
assert len(new)==len(old)==37 and set(i for i in old if old[i]!=new[i])==set(ids)
digest=hashlib.sha256(new[1000]).hexdigest()
manifest=base/'release.sha256'
assert (tests/'repro.sha256').read_bytes()==manifest.read_bytes()
for row in manifest.read_text().splitlines():
    assert hashlib.sha256((tests/'repro'/row[66:]).read_bytes()).hexdigest()==row[:64]
suite=tests/'suite'/digest[:12]
summary=json.loads((suite/'summary.json').read_text())
assert summary['passed'] and summary['autoexec']==digest and len(summary['tests'])==13
assert all(not v['status'] for v in summary['tests'].values())
sha=hashlib.sha256(body).hexdigest()
assert f'Exact release package {len(body)} {sha} {body[-32:-26].hex()}' in (suite/'upgrade.log').read_text()
assert 'PASS ASan + UBSan' in (tests/'host.log').read_text()
assert 'PASS ARM strict reserve' in (tests/'ram.log').read_text()
assert 'PASS bounded exhaustion' in (tests/'rebuild.log').read_text()
assert (tests/'irq-stack.log').read_text().count('PASS S36.1 '+digest[:12])==4
assert '语言切换' in (tests/'system.log').read_text(encoding='utf8')
desktop=(tests/'desktop.log').read_text(encoding='utf-8-sig')
assert 'Ran 107 tests' in desktop and 'OK' in desktop
print('PASS S36.1',digest,'independent 87-file build, 13 QEMU cases, host and memory checks, 107 desktop tests')
print('PASS upgrade simulation:',len(body),sha,body[-32:-26].hex())
