"""Read-only acceptance check. Requires the local S29.1 lab results, not a physical card."""
from pathlib import Path
import hashlib,json,sys
here=Path(__file__).resolve().parent
root=here.parents[1]
tests=root/"private/organization/s29a-tests"
sys.path.insert(0,str(root/"tools"))
from s29a_trace import decode

def must(condition,reason):
    if not condition:raise SystemExit(f"FAIL {reason}")

def manifest(p):
    files={}
    for l in p.read_text().splitlines():
        h,k=l.split("  ",1)
        must(k not in files and not Path(k).is_absolute() and '..' not in Path(k).parts,k)
        files[k]=h
    return files

def checkdir(base,current):
    must({p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file()}==set(current),base)
    for k,h in current.items():
        must(hashlib.sha256((base/k).read_bytes()).hexdigest()==h,k)

def verify():
    current=manifest(here/'release.sha256')
    old=manifest(here.parent/'s29/release.sha256')
    must(len(current)==87 and set(current)==set(old),'release layout')
    must({k for k in old if current[k]!=old[k]}=={
        'autoexec.bin','ML/modules/700D_115.sym','ML/modules/jpwatch.mo','ML/FILM/READ.ME'},'unexpected delta')
    base=root/'build/700D.115-s29a'
    checkdir(base,current)
    checkdir(tests/'repro',current)
    must(" studio_jp_snapshot" in (base/"ML/modules/700D_115.sym").read_text(),"module interface")
    print('PASS 87 files, two builds, 4 changes, 83 identical')
    for log,text in [('full.log','已确认待机'),('core.log','28 blocked states'),('compat/gate.log','PASS 48 complete'),
                     ('trace/worker.log','PASS JP29 v2 read compatibility')]:
        must(text in (tests/log).read_text(encoding='utf8'),log)
    for name in ['off','missed','cancel','idle','play','resize']:
        d=tests/('rc2-idle3' if name=='idle' else 'rc2-'+name)
        must('shutdown OK' in d.with_suffix('.log').read_text(encoding='utf8'),name)
        logs=sorted(d.glob('JP*.BIN'))
        if name=='play':
            must(logs.pop(0).read_bytes()==b'leave this untouched','old trace')
        mode={'play':1,'resize':2,'idle':4}.get(name)
        must(len(logs)==int(mode is not None),name)
        if mode:
            data=decode(logs[0].read_bytes())
            h,x=data['header'],data['extra']
            must(h['mode']==mode and h['ticks']>50 and h['span']>1000 and h['reason']==2 and x['mem_n']>=5 and x['save_wait_ms']>=1000,name)
            must(bool(x['task_sample'])==(mode==2) and x['evidence']&96==96,name)
            if mode!=4:must(x['trigger_label']==('MENU' if mode==2 else 'PLAY'),name)
            print('PASS',name,h['ticks'],'samples',x['mem_n'],'memory snapshots')
    for session in ['rc2-idle','rc2-idle2']:
        h=decode((tests/session/'JP000000.BIN').read_bytes())['header']
        must(h['reason']==4 and h['cost_max']>500,session)
    print('PASS 2 timer protection stops, 6 observer sessions, menus, worker, core, compatibility matrix')
    def report(name):
        d=json.loads((tests/'pause'/(name+'.json')).read_text())
        if name!='baseline':must(d['autoexec']==current['autoexec.bin'],name)
        return d
    def pool(name,label):
        return next(r['studio_rt_spare_bytes'] for r in report(name)['states'] if r['label']==label)
    must(pool('baseline','holding')>0 and pool('play','holding')==0 and pool('play','half')>0,'PLAY')
    for case in ['play','halt','cr2','repeat']:
        c=report(case)['checks']
        for key in ['IMG_3172.JPG','IMG_3172.CR2']:
            must(c[key]['source']==c[key]['backup'] and c[key]['dcim']==report('baseline')['checks'][key]['dcim'],case+key)
    must('play=1/1/0/1063128' in str(report('play')['checks']['logs']),'resume')
    must('play=2/2/0/1063128' in str(report('repeat')['checks']['logs']),'repeat')
    for case in ['jpg','raw']:
        must(report(case)['states'][-1]['label']=='refused','file changed '+case)
    must(report('cancel')['states'][-1]['label']=='cancelled','cancel')
    print('PASS S29.1 release checks')
if __name__=='__main__':verify()
