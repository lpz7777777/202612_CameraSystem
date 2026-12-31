"""S35.1 -> S36. Offline by default. No install command."""
import argparse
import json
from pathlib import Path
import sys

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'studio-link'))
import link_client as link
from link_client import guard

tests=root/'private/organization/s36-tests'
ids=[1018,1003,1001,1000]
def seal(folder,manifest):
    table={line[66:]:line[:64] for line in manifest.read_text().splitlines()}
    guard(len(table)==87 and all(link.sha((folder/k).read_bytes()).hex()==v for k,v in table.items()),'发布目录校验失败')
    return table

def plan():
    previous=link.device_release({'build':'S35.1'})
    current=link.device_release({'build':'S36'})
    a=seal(previous,root/'firmware/s35a/release.sha256')
    b=seal(current,root/'firmware/s36/release.sha256')
    guard(a.keys()==b.keys() and {k for k in a if a[k]!=b[k]}=={link.MAP[i] for i in ids},'变更范围不匹配')
    old,new=link.local_release(previous),link.local_release(current)
    body=link.bundle(old,new,ids)
    guard(link.check_bundle(body)==ids,'差异包错误')
    return old,new,body

def check(session,install):
    s=session.status()
    expected='S35.1' if install else 'S36'
    guard(session.token and s['build']==expected and
          s.get('write')==1 and s.get('busy')==0 and s.get('queued')==0 and
          s.get('received')==0 and not s.get('paused') and s.get('io')==0 and s.get('error')==0,'机身版本、授权或队列状态不符合预期')
    if install:
        guard(s.get('battery',0)>=2 and (link.remembered(s) or s.get('ttl',0)>=45) and session.info(1019) is None,
              '电量、授权时间不足或暂存区非空，停止传输')
    else:
        guard(link.remembered(s) and s.get('ttl')==0,'未启用长期授权')
    return link.public_result(dict(status=s))['status']

def device(step,old,new,body):
    guard(step in ('stage','verify','finish'),'未知升级步骤')
    cams=link.enumerate_devices(timeout=8,backend='wpd')
    guard(len(cams)==1,'请仅连接一台 700D')
    stage=step=='stage'
    with link.WpdDevice(cams[0]['id'],timeout=15) as dev:
        session=link.Session(dev)
        record=dict(status=check(session,stage),size=len(body),sha256=link.sha(body).hex())
        p,data,_,count=session.collect('backup')
        guard(data==(old if stage else new) and count==37 and link.local_release(p,True)==data,'实机文件或备份不匹配')
        record.update(matched=count,backup=str(p.relative_to(root)),changes=[link.MAP[i] for i in ids])
        check(session,stage)
        if stage:
            record['code']=session.upload(body,require_empty=True)
        else:
            n=session.info(1019)
            if n is not None:
                guard(n==len(body) and session.read(1019,n,'S36')==body,'暂存区不是本次包，原样保留')
                if step=='finish':
                    guard(check(session,False)['battery']>=2,'电量低，保留暂存包')
                    session.call(5)
                    guard(session.info(1019) is None,'暂存包清理未确认')
            record['inbox']=session.info(1019)
            logs,_,rows,count=session.collect('logs')
            record.update(logs=str(logs.relative_to(root)),files=count,jobs=len(rows),after=check(session,False))
    link.persist(tests,'usb-'+p.name+'.json',json.dumps(record,indent=2).encode())
    print(json.dumps(record,ensure_ascii=False,indent=2))

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('step',nargs='?',default='plan',choices=['plan','stage','verify','finish'])
    step=cli.parse_args().step
    old,new,body=plan()
    if step=='plan':print('Offline plan',len(body),link.sha(body).hex(),body[-32:-26].hex())
    else:device(step,old,new,body)
