"""S39 fixed full-width hardware trial. Use read for recovery. start is never retried."""
from pathlib import Path
import json,time,sys,hashlib,argparse,struct
here=Path(__file__).resolve().parent
root=here.parents[1]
sys.path.insert(0,str(root/'studio-link'))
import remote,digic,sample36,review,link_client as link
from link_client import guard

BUILD='S39'
INFO=0x81200540
FIELDS='magic seq phase fail small heap minimum available before acquired released after owner blocker final guard attempts callbacks returned done decoded graded encoded allocs'.split()
def decode(blob,seq):
    data=struct.unpack('<72I',blob)
    r=dict(zip(FIELDS,data[:24]))
    off=24
    for k,n in [('us',13),('rc',13),('length',12),('color',10)]:
        r[k]=list(data[off:off+n])
        off+=n
    guard(r['magic']==0x39334a49 and r['seq']==seq and seq>0 and r['phase']<=6 and
          r['done']<=1 and r['attempts']<=13 and r['guard']<=39,'invalid band report')
    if r['done'] and not r['fail']:
        guard((r['before'],r['acquired'],r['released'],r['after'],r['owner'],r['blocker'],r['final'])==
              (65536,1,1,65536,0,0,0),'service did not return to its original state')
        guard(r['phase']==6 and r['guard']==0 and not any(r['rc']) and r['callbacks']==r['attempts']==r['returned']==13
              and r['decoded']==1 and r['graded']==10 and r['encoded']==12 and r['minimum']>=20480
              and all(591<=n<409600 for n in r['length']),'inconsistent success report')
    return r
def part(session,k,n):
    return b''.join(session.call(6,k,off,min(n-off,16384)) for off in range(0,n,16384))
def public(s):return link.public_result({'status':s})['status']
def run(start):
    length=288
    version='s39'
    folder=root/'private/organization'/f'{version}-tests'/'camera-band'/time.strftime('%y%m%d-%H%M%S')
    folder.mkdir(parents=True)
    print(folder,flush=True)
    def log(k,obj):(folder/k).write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding='utf8')
    with remote.connection('wpd') as session:
        s=session.status()
        log('before.json',public(s))
        guard(s['build']==BUILD and s.get('lab')==3 and s.get('persistent') and s.get('token') and
              not (s.get('error') or s.get('io') or s.get('received') or s.get('busy')),'Need matching idle firmware and Test+')
        seq=s['lab_seq']
        def check():
            b=session.status()
            guard((b['token'],b['file'],b['lab'],b['build'])==(s['token'],s['file'],3,BUILD) and
                  b['uptime_ms']>=s['uptime_ms'] and not (b['busy'] or b['error'] or b['io'] or b['queued'] or b['received']),
                  'camera changed, do not restart job')
            return b
        if start:
            guard(s['small']>=20480 and review.can_capture(dict(s,authorized=True)) and seq==0 and
                  session.info(1019) is None and s['uptime_ms']>=10000,'Unready, already used, low reserve or startup in progress')
            seq+=1
            session.call(7,12,seq-1,0)
            until=time.monotonic()+5
            while time.monotonic()<until:
                time.sleep(.15)
                b=check()
                guard(b['lab_seq'] in (seq,seq-1),'Concurrent request')
                if b['lab_seq']==seq and b['lab_result']!=1:break
            guard(b['lab_seq']==seq and b['lab_result']==2,'Not started, no retry')
            time.sleep(6.3)
        b=check()
        guard(b['lab_seq']==seq and b['lab_result']==2,'Invalid sequence')
        for _ in range(60):
            report=decode(session.call(6,INFO,0,length),seq)
            if report['done']:break
            print('phase',report['phase'],'graded',report['graded'],'encoded',report['encoded'],flush=True)
            time.sleep(.6)
            check()
        print(report,flush=True)
        log('report.json',report)
        guard(report['done'] and not report['fail'],'stopped, do not retry')
        def store(k,n,name):
            data=part(session,k,n)
            guard(len(data)==n and data==part(session,k,n),'unstable device buffer')
            if name.endswith('.jpg'):
                guard(data[:2]==b'\xff\xd8' and data[-2:]==b'\xff\xd9','frame markers missing')
            (folder/name).write_bytes(data)
            print(name,n,hashlib.sha256(data).hexdigest()[:12],flush=True)
        store(INFO+1,580608,'decode.uyvy')
        for i,n in enumerate(report['length'],1):
            store(INFO+1+i,82944,f'{i:02d}.uyvy')
            store(INFO+13+i,n,f'{i:02d}.jpg')
        guard(report==decode(session.call(6,INFO,0,length),seq),'report changed')
        after=check()
        log('after.json',public(after))
        print('small',s['small'],after['small'],'battery',after['battery'])
        d=digic.read(session,seq,BUILD)
        log('digic.json',d)
        e=sample36.read(session,d['header'],BUILD)
        log('edges.json',e)
        print('R25 W18',d['header']['rd25'],d['header']['wr18'],e['summary'])
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['start','read'])
    run(parser.parse_args().action=='start')
