"""Check release pairs, the real host parser, firmware and recorded tests, offline."""
from pathlib import Path
import sys,json,hashlib
here=Path(__file__).resolve().parent
root=here.parents[1]
tests=root/'private/organization/link-tests'
sys.path.insert(0,str(root/'studio-link'))
import link_client as client
def check(a,m):
    if not a:raise SystemExit('FAIL '+str(m))
def seal(p):
    return {l[66:]:l[:64] for l in (p/'release.sha256').read_text().splitlines()}
def main():
    old=seal(here.parent/'s29a')
    current=seal(here)
    check(len(current)==87 and set(old)==set(current),'layout')
    for folder in [client.RELEASE,tests/'repro']:
        check({p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()}==set(current),folder)
        for name,h in current.items():check(hashlib.sha256((folder/name).read_bytes()).hexdigest()==h,name)
    changes=[name for name in current if current[name]!=old[name]]
    check(set(changes)<=set(client.MAP.values()),changes)
    modules=[x for x in changes if x.endswith('.mo')]
    for k in modules:
        a=(root/'build/700D.115-s29a'/k).read_bytes()
        b=(client.RELEASE/k).read_bytes()
        diff=[i for i in range(min(len(a),len(b))) if a[i]!=b[i]]
        check(len(a)==len(b) and diff[-1]-diff[0]<16 and all(48<=a[i]<=57 and 48<=b[i]<=57 for i in diff),k)
    check(len(changes)==23 and len(modules)==19,'changed paths')
    print('PASS two releases x 87 hashes; 4 core/resource changes + 19 module timestamp-only updates')
    check(len(client.local_release(None))==37,'USB file IDs')
    check(len(client.control('offline')['rows'])==5,'S29.1 log compatibility')
    boot=tests/'ptp'/('boot-'+current['autoexec.bin'][:8])
    d=json.loads((boot/'states.json').read_text())
    check(d['autoexec']==current['autoexec.bin'],'wrong emulator build')
    for k,n in dict(boot1=0,read=1,upload=2,off=0,readagain=1,home1=1,boot2=0,off2=0).items():
        check(d['states'][k]['sl_access']==n,k)
    for f,s in [('full.log','已确认待机'),('round.log','PASS Studio Link round trip'),
                ('ptp/loop.log','PASS simulated transport + real ARM callbacks'),('ptp/check.log','PASS 108 PTP requests'),('ui/real.log','PASS'),('transport.log','OK')]:
        check(s in (tests/f).read_text(encoding='utf-8-sig'),f)
    print('PASS S29.2 release checks')
if __name__=='__main__':main()
