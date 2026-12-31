"""S38 Windows test. Explicit 'start' exactly once. 'read' only fetches the current report."""
from pathlib import Path
import json,time,sys,hashlib,argparse,struct
here=Path(__file__).resolve().parent
root=here.parents[1]
sys.path.insert(0,str(root/'studio-link'))
import remote,digic,sample36,review,link_client as link
from link_client import guard

BUILD='S38'
INFO=0x81200540
FIELDS='magic seq phase fail small heap largest available op init token_in_use paused guard callbacks length done dec_rc enc_rc dec_us enc_us delta head tail attempts'.split()
def decode(blob,seq):
    extra='before acquired released after owner blocker wait_ms final'.split() if BUILD=='S38.1' else []
    fields=FIELDS+extra
    r=dict(zip(fields,struct.unpack('<%dI'%len(fields),blob)))
    guard(r['magic']==0x38334a49 and r['seq']==seq and seq>0 and r['phase']<=6 and
          r['done']<=1 and r['attempts']<=2 and r['guard']<=5,'stale or invalid chart report')
    if r['done'] and not r['fail']:
        if extra:
            guard((r['before'],r['acquired'],r['released'],r['after'],r['owner'],r['blocker'],r['final'])==
                  (65536,1,1,65536,0,0,0),'service ownership not restored')
        guard(r['phase']==6 and r['guard']==r['dec_rc']==r['enc_rc']==0 and r['callbacks']==r['attempts']==2 and
              591<=r['length']<262144 and r['head']==0xffd8 and r['tail']==0xffd9 and r['delta']<=2,'invalid success report')
    return r
def part(session,k,n):
    return b''.join(session.call(6,k,off,min(n-off,16384)) for off in range(0,n,16384))
def public(s):return link.public_result({'status':s})['status']
def run(start):
    length=128 if BUILD=='S38.1' else 96
    version='s38a' if BUILD=='S38.1' else 's38'
    folder=root/'private/organization'/f'{version}-tests'/'chart'/time.strftime('%y%m%d-%H%M%S')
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
        report=decode(session.call(6,INFO,0,length),seq)
        print(report,flush=True)
        log('report.json',report)
        guard(report['done']==1,'Chart job still running. No more requests.')
        if report['phase']>=3 and not report['guard']:
            raw=part(session,INFO+1,38400)
            guard(raw==part(session,INFO+1,38400),'Decode changed between reads')
            (folder/'decoded.uyvy').write_bytes(raw)
        if not report['fail']:
            jpg=part(session,INFO+2,report['length'])
            guard(jpg==part(session,INFO+2,len(jpg)) and jpg[:2]==b'\xff\xd8' and jpg[-2:]==b'\xff\xd9','Unstable JPEG')
            (folder/'output.jpg').write_bytes(jpg)
            print('JPEG',len(jpg),hashlib.sha256(jpg).hexdigest())
        guard(report==decode(session.call(6,INFO,0,length),seq),'Report changed')
        after=check()
        log('after.json',public(after))
        print('small',s['small'],after['small'],'battery',after['battery'])
        d=digic.read(session,seq,BUILD)
        log('digic.json',d)
        e=sample36.read(session,d['header'],BUILD)
        log('edges.json',e)
        print('R25 W18',d['header']['rd25'],d['header']['wr18'],e['summary'])
        guard(report['fail']==0,'Stopped, no retry')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['start','read'])
    run(parser.parse_args().action=='start')
