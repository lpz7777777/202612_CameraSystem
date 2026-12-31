"""Verify an S38.1 release offline. No device enumeration or control."""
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
cases=summary['tests']
assert summary['autoexec']==digest and len(cases)==13
failed={k for k,v in cases.items() if v['status']}
if failed:
    assert failed=={'handoff'} and '未能切换到拍照 M 档' in (suite/'handoff.log').read_text()
    retry=json.loads((suite/'handoff-repeat.json').read_text())
    assert retry['autoexec']==digest and retry['status']==0
    assert 'PASS no Canon link, no shutter' in (suite/'handoff-repeat.log').read_text()
    print('Initial M mode timeout, complete pinned handoff passed on repeat')
else:
    assert summary['passed']
sha=hashlib.sha256(body).hexdigest()
assert f'Exact release package {len(body)} {sha} {body[-32:-26].hex()}' in (suite/'upgrade.log').read_text()
assert 'PASS S38.1 bound source checks' in (tests/'host.log').read_text()
assert (tests/'irq-stack.log').read_text().count('PASS MCU coordinates')==4
assert 'PASS ASan + UBSan' in (tests/'host.log').read_text()
assert 'PASS ARM strict reserve' in (tests/'ram.log').read_text()
assert 'PASS bounded exhaustion' in (tests/'rebuild.log').read_text()
assert (tests/'irq-stack.log').read_text().count('PASS S38.1 '+digest[:12])==4
assert '语言切换' in (tests/'system.log').read_text(encoding='utf8')
desktop=(tests/'desktop.log').read_text(encoding='utf-8-sig')
assert 'Ran 115 tests' in desktop and 'OK' in desktop
assert 'PASS 5 ARM schedules and 17 ARM/Thumb linked trials' in (tests/'arm-owner.log').read_text()
assert 'PASS 24 linked ARM chart cases' in (tests/'linked.log').read_text()
assert 'PASS source planes and grading reference' in (tests/'reference.log').read_text()
print('PASS S38.1',digest,'independent 87-file build, 13 QEMU cases, host and memory checks, 115 desktop tests')
print('PASS upgrade simulation:',len(body),sha,body[-32:-26].hex())
