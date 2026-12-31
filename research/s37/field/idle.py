"""Run a matched 5-second S37 control window. Never open Canon SDK."""
import json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'studio-link'))
import remote,digic,link_client as link
if __name__=='__main__':
    with remote.connection('wpd') as session:
        s=session.status()
        link.guard(s.get('build') in ('S37','S37.1') and s.get('lab')==3 and session.info(1019) is None,'请检查版本和队列')
        a=remote.handoff(session,s,True)
        # The handoff itself never operates the shutter. The token expires unused.
        time.sleep(6.5)
        b=session.status()
        link.guard((b['token'],b['lab_seq'],b['file'])==a[:3] and not b['busy'],'本次待机对照无效')
        d=digic.read(session,a[1],s['build'])
        p=link.folder('controls')
        link.persist(p,'idle.json',json.dumps(d,indent=2).encode())
        import sample36
        edge=sample36.read(session,d['header'],s['build'])
        link.persist(p,'edges.json',json.dumps(edge,indent=2).encode())
        print(p,d['header'],edge['summary'])
