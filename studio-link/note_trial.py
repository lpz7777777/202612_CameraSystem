"""S29.2 on-camera installation rehearsal, only the packaged READ.ME can change.

Offline plan by default. Never issues installation or power commands. Each
step requires the user to reopen Upload after a physical reboot. Only the
verified inbox from the preceding step may be cleared.
"""
import argparse
import json
import sys

import link_client as link
from link_client import guard
from trial import NOTE, INBOX, open_camera

ORIGINAL = '71a1df12cb1c4a84e97874202b6ea2d4f5734e3ff790f2ea6b63432233b14a9d'
LINE = b'\r\nStudio Link S29.2 USB test 1018 - temporary text only.\r\n'


def packages():
    original = link.local_release(None)
    guard(link.MAP[NOTE]=='ML/FILM/READ.ME' and
          link.sha(original[NOTE]).hex()==ORIGINAL,'说明文件基线不一致。')
    marked = dict(original)
    marked[NOTE] += LINE
    add = link.bundle(original, marked, {NOTE})
    undo = link.bundle(marked, original, {NOTE})
    for p in (add,undo):
        guard(link.check_bundle(p)==[NOTE],'差异包超出说明文件范围。')
    return original, marked, add, undo


def verify_slot(session,previous):
    s=session.status()
    guard(session.token and s.get('write')==1 and s.get('build')=='S29.2' and
          s.get('battery',0)>=2 and s.get('busy')==0 and s.get('queued')==0 and
          s.get('error')==0 and s.get('ttl',0)>=45 and s.get('received')==0,
          '请检查机身版本、重启、Upload 授权、余电与空闲状态。')
    n=session.info(INBOX)
    if n is None:
        return False
    guard(previous and n==len(previous) and session.read(INBOX,n,'核对上一步的包')==previous,
          '暂存文件不属于上一步，保留现场。')
    return True


def step(session,action):
    original,marked,add,undo=packages()
    source,previous,package={
        'mark':(original,None,add),
        'restore':(marked,add,undo),
        'finish':(original,undo,None)
    }[action]
    found=verify_slot(session,previous)
    folder,files,_,n=session.collect('backup')
    guard(n==37 and files==source==link.local_release(folder,True),
          '机内文件或本机备份不符合本步骤预期。未进行任何写操作。')
    guard(verify_slot(session,previous)==found,'暂存区已变化，停止测试。')
    result={'step':action,'before_backup':folder.name,'verified_files':n,
            'before_note_sha256':link.sha(files[NOTE]).hex(),'previous_slot_verified':found}
    if package:
        code=session.upload(package)
        guard(session.read(NOTE,len(files[NOTE]),link.MAP[NOTE])==files[NOTE],
              '完成暂存后说明文件发生变化，禁止继续安装。')
        result.update(id=NOTE,bytes=len(package),sha256=link.sha(package).hex(),code=code)
    else:
        if found:
            session.call(5)
        guard(not verify_slot(session,None),'未清空测试暂存文件。')
        result.update(release_matches=True,empty=True)
    log=link.folder('note-tests')
    link.persist(log,'result.json',json.dumps(result,indent=2).encode())
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--step',choices=['mark','restore','finish'])
    args=parser.parse_args()
    if not args.step:
        orig,marked,add,undo=packages()
        print('OFFLINE',link.MAP[NOTE],len(orig[NOTE]),'->',len(marked[NOTE]),
              'bytes, package lengths',len(add),len(undo))
        sys.exit()
    try:
        devices=link.enumerate_devices(timeout=8,backend='wpd')
        guard(len(devices)==1,'需恰好连接一台 700D。')
        with open_camera(devices[0]['id']) as session:
            report=step(session,args.step)
        print('PASS',report)
    except (RuntimeError,ValueError,KeyError,OSError) as exc:
        sys.exit(f'已停止。请勿安装或重发。{exc}')
