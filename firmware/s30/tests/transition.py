"""S29.2 -> S30 or S30 -> S30.1. Offline by default. No install command."""
import argparse
import json
from pathlib import Path
import sys

root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'studio-link'))
import link_client as link
from link_client import guard

tests=root/'private/organization/s30-tests'
ids=[1018,1004,1003,1001,1000]
def seal(folder,manifest):
    table={line[66:]:line[:64] for line in manifest.read_text().splitlines()}
    guard(len(table)==87 and all(link.sha((folder/k).read_bytes()).hex()==v for k,v in table.items()),'发布目录校验失败')
    return table

def plan(remote=False):
    previous=link.device_release({'build':'S30' if remote else 'S29.2'})
    current=link.device_release({'build':'S30.1' if remote else 'S30'})
    a=seal(previous,(root/'firmware/s30' if remote else link.FIRM)/'release.sha256')
    b=seal(current,(root/'firmware/s30/remote' if remote else root/'firmware/s30')/'release.sha256')
    guard(a.keys()==b.keys() and {k for k in a if a[k]!=b[k]}=={link.MAP[i] for i in ids},'差异范围错误')
    old,new=link.local_release(previous),link.local_release(current)
    body=link.bundle(old,new,ids)
    guard(link.check_bundle(body)==ids,'差异包错误')
    return old,new,body

def check(session,install):
    s=session.status()
    expected=('S30' if install else 'S30.1') if remote else ('S29.2' if install else 'S30')
    guard(session.token and s['build']==expected and
          s.get('write')==1 and s.get('busy')==0 and s.get('queued')==0 and
          s.get('received')==0 and s.get('error')==0,'机身版本、授权或队列状态不符合预期')
    if install:
        guard(s.get('battery',0)>=2 and (link.remembered(s) or s.get('ttl',0)>=45) and (restage or session.info(1019) is None),
              '电量、授权时间不足或暂存区非空，停止传输')
    else:
        guard(link.remembered(s) and s.get('ttl')==0,'未启用长期授权')
    return link.public_result(dict(status=s))['status']

def device(step,old,new,body):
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
            if restage:
                guard(session.info(1019)==len(body) and session.read(1019,len(body),'核对上次未安装的包')==body,
                      '暂存文件不完全相同，保留原状')
                record['restaged_after_restart']=True
            record['code']=session.upload(body)
        else:
            n=session.info(1019)
            if n is not None:
                guard(n==len(body) and session.read(1019,n,'S30')==body,'暂存区不是本次包，原样保留')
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
    cli.add_argument('--remote',action='store_true',help='Only transition from S30 to S30.1')
    cli.add_argument('--restage',action='store_true',help='After a reboot, only replace the same verified stale packet')
    args=cli.parse_args()
    restage=args.restage
    if restage and args.step!='stage':cli.error('Use --restage only with stage')
    step,remote=args.step,args.remote
    if remote:
        tests=root/'private/organization/s30a-tests'
        ids.remove(1003)
    old,new,body=plan(remote)
    if step=='plan':print('Offline plan',len(body),link.sha(body).hex())
    else:device(step,old,new,body)
