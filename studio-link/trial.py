"""S29.2 USB transfer exercise. Default is entirely offline, never installs a file."""
from contextlib import contextmanager
import argparse
import json
import sys
from time import monotonic

import link_client as link
from link_client import guard

NOTE = 1018
INBOX = 1019
CHUNK = 4096


def payload(release):
    # Use only the existing READ.ME. A non-camera model number makes this
    # packet non-installable even if someone presses SET twice by mistake.
    packet = link.bundle(release, release, {NOTE})
    guard(link.check_bundle(packet) == [NOTE], '说明文件编号异常。')
    blob = packet[:4] + bytes(4) + packet[8:-32]
    return blob + link.sha(blob)


@contextmanager
def open_camera(identity):
    with link.WpdDevice(identity, timeout=15) as device:
        yield link.Session(device)


def preflight(session, expected, token=None):
    s = session.status()
    guard(s['build']=='S29.2' and session.token and s.get('write')==1 and
          (token is None or session.token==token), '需要同一轮 S29.2 Upload 授权。')
    guard(s.get('battery',0)>=2 and s.get('busy')==0 and s.get('queued')==0 and
          s.get('error')==0 and s.get('ttl',0)>=45, '相机状态或剩余时间不满足测试条件。')
    guard(s.get('received')==len(expected) and
          session.info(INBOX)==(len(expected) or None), '暂存长度不符，保留现场。')
    if expected:
        guard(session.read(INBOX,len(expected),'核对私有暂存区')==expected,
              '暂存内容不符，保留现场。')
    return session.token


def run(connect):
    release=link.local_release(None)
    packet=payload(release)
    out=link.folder('transfer-tests')
    start=monotonic()
    def log(event,**fields):
        info=dict(event=event,seconds=round(monotonic()-start,3),**fields)
        with (out/'events.jsonl').open('a',encoding='utf8') as fp:
            fp.write(json.dumps(info)+'\n')
        print(info,flush=True)
    print(out,flush=True)
    def send(session,offset):
        b=packet[offset:offset+CHUNK]
        session.call(4,len(packet),offset,len(b),b)
        log('ack',offset=offset,size=len(b))
    with connect() as session:
        token=preflight(session,b'')
        backup,files,_,n=session.collect('backup')
        guard(files==release==link.local_release(backup,True),'机内和发行版或备份不同。')
        preflight(session,b'',token)
        log('empty-and-backed-up',files=n,backup=backup.name,sha256=link.sha(packet).hex())
        send(session,0)
    # Deliberately end one clean PC session after an acknowledged block.
    # Never retry a write whose result is uncertain.
    with connect() as session:
        preflight(session,packet[:CHUNK],token)
        log('reconnected-prefix-verified',size=CHUNK)
        for pos in range(CHUNK,len(packet),CHUNK):
            send(session,pos)
        preflight(session,packet,token)
        log('complete-readback',size=len(packet))
        # Only remove this run's own bytes, never an existing/partial package.
        session.call(5)
        preflight(session,b'',token)
        log('cleared')
        for i,b in release.items():
            guard(session.info(i)==len(b) and session.read(i,len(b),link.MAP[i])==b,
                  '受管文件不一致 '+link.MAP[i])
        preflight(session,b'',token)
        log('verified-unchanged',files=len(release))
    return out


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--exercise-empty-slot',action='store_true',
                     help='Write and clear only a verified, initially empty test slot.')
    args=cli.parse_args()
    if not args.exercise_empty_slot:
        data=payload(link.local_release(None))
        print('OFFLINE',len(data),'bytes, model 0, sha256',link.sha(data).hex())
        sys.exit()
    try:
        devices=link.enumerate_devices(timeout=8,backend='wpd')
        guard(len(devices)==1,'需恰好连接一台 700D。')
        print('PASS',run(lambda:open_camera(devices[0]['id'])))
    except (RuntimeError,ValueError,KeyError,OSError) as exc:
        sys.exit(f'已停止。请勿在相机上安装或自动重发。{exc}')
