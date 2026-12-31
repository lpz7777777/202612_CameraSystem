"""Verify release, evidence and routes without opening a mounted card."""
import hashlib,json,sys,subprocess,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parents[1];sys.path.insert(0,str(root/'tools'))
import s29_trace as parser
data=root/'private/organization/s29-tests'
def check(ok,msg):
    if not ok:raise ValueError(msg)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def manifest(folder):return {p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file()}
def expected(file):return {s[66:]:s[:64] for s in file.read_text().splitlines()}
old=manifest(root/'build/700D.115-s28')
new=root/'build/700D.115-s29'
pay=manifest(new)
check(old==expected(here.parent/'s28/release.sha256'),'base mismatch')
check(pay==manifest(data/'repro')==expected(here/'release.sha256') and len(pay)==87,'repro mismatch')
check(set(old)<=set(pay) and {k for k in pay if old.get(k)!=pay[k]}==
      {'ML/modules/jpwatch.mo','ML/data/zh_cn.bin','ML/FILM/READ.ME'},'unexpected release delta')
imports={s.split()[-1] for s in subprocess.check_output(['arm-none-eabi-nm','-u',new/'ML/modules/jpwatch.mo'],text=True).splitlines()}
check(len(imports)==40 and imports==set((data/'imports.txt').read_text().split()),'module dependencies changed')
check(imports<={s.split()[-1] for s in (new/'ML/modules/700D_115.sym').read_text().splitlines() if s},'unresolved symbol')
check(not any(s.startswith(('SetED','StartED','Connect','Register','Abort','FIO_Remove','FIO_Rename','FIO_Create')) for s in imports),'active hardware path')
print('PASS matching payloads, 87 files, 3 changes, 40 resolved imports, S28 software pipeline')
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(['gcc','-O2','-fsanitize=address,undefined','-no-pie','-Wall','-Werror',here/'test_record.c','-o','test_record'],cwd=tmp,check=True)
    subprocess.run(['./test_record'],cwd=tmp,check=True)
    subprocess.run([sys.executable,'-B',here/'test_trace.py'],cwd=tmp,check=True)
cfg=json.loads((data/'commands.json').read_text())
for label in ('off','cancel','stop','idle','play','limit','repeat'):
    name='release-'+label
    check(name in cfg,'missing test')
    f=data/name
    log=(data/(name+'.log')).read_text()
    check('shutdown OK' in log and 'Traceback' not in log,label)
    files=sorted(f.glob('JP*.BIN'))
    if label=='play':
        check(files.pop(0).read_bytes()==b'leave this untouched','replaced prior log')
        check(files[0].name=='JP000001.BIN','wrong log sequence')
    if label=='off':
        check(all((f/f'cam-{n}.png').exists() for n in ('jp','toggle','debug')),'toggle')
    logs=[parser.decode(p.read_bytes()) for p in files]
    check([d['header']['mode'] for d in logs]==dict(idle=[4],limit=[4],play=[1],repeat=[2,3]).get(label,[]),label)
    for d in logs:
        h=d['header']
        check(h['reason']==(1 if label=='limit' else 2) and h['ticks']>300 and h['on']>0 and h['err']==0,label)
        if label=='play':
            keys=[m['key'] for m in d['markers']]
            check(keys.count('PLAY')==2 and 'left' in keys and 'right' in keys and any(m['play'] for m in d['markers']),keys)
        if label=='limit':check(29000<h['span']<31000,'deadline')
        print(name,d['label'],h['ticks'],'ticks',h['span'],'ms',d['stop'])
    print('PASS',label,len(logs),'new files')
check('PASS unchanged RAW samples 111767040' in (data.parent/'s28-field/photo.log').read_text(),'sensor')
check('48 DRI refusals, 48 exact returns' in (root/'research/s29/stripes/validation.log').read_text(),'DRI')
check('PASS 17 shared identifiers' in (data/'native/flow.log').read_text(),'native')
print('PASS S29 release checks')
