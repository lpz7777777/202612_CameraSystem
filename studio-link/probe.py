"""Read-only real device acceptance check. Saves no serial numbers or photo data."""
from pathlib import Path
from datetime import datetime
import sys, json, argparse, hashlib
import link_client as link
from transport import WpdDevice, enumerate_devices
def run(backend,logs=False):
    devices=enumerate_devices(timeout=8,backend=backend)
    print(f'{backend} EOS 700D endpoints: {len(devices)}',flush=True)
    if len(devices)!=1:return 2
    with WpdDevice(devices[0]['id'],timeout=15) as d:
        client=link.Session(d)
        state=client.status()
        print({k:v for k,v in state.items() if k!='token'},flush=True)
        if not state['token']:return 3
        if state['write']:raise RuntimeError('请只授予读取权限。')
        if not logs:return 0
        if state['busy']:raise RuntimeError('机身忙，请退出取景或回放。')
        n=client.info(1)
        link.guard(n and 0<n<=256*1024,'未找到 S28.LOG')
        raw=client.read(1,n,'S28.LOG')
        rows=link.parse_rows(raw)
        saved=(link.ROOT/'private/organization/s29a-field/card/ML/FILM/S28.LOG').read_bytes()
        link.guard(raw.startswith(saved),'日志与装卡前快照不匹配，需核查。')
        # Verify a binary file with several full chunks and a partial last chunk.
        data=client.read(1001,client.info(1001),'700D_115.sym')
        link.guard(data==(link.device_release(state)/link.MAP[1001]).read_bytes(),'符号表不同，请先核对安装版本。')
        end=client.status()
        link.guard(not end['write'],'权限已变化')
        p=link.folder('read-tests')
        link.persist(p,'ML/FILM/S28.LOG',raw)
        link.persist(p,link.MAP[1001],data)
        report=dict(backend=backend,build=state['build'],log_bytes=len(raw),rows=len(rows),
            previous_match=raw==saved,previous_prefix=raw.startswith(saved),
            appended_rows=len(link.parse_rows(raw[len(saved):])),
            log_sha256=link.sha(raw).hex(),sym_bytes=len(data),
            sym_sha256=link.sha(data).hex(),last=rows[-1]['photo'],read_only=True)
        link.persist(p,'result.json',json.dumps(report,indent=2).encode())
        print('PASS',p,report)
    return 0
if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--backend',choices=('wpd','wia'),default='wpd')
    cli.add_argument('--logs',action='store_true')
    a=cli.parse_args()
    try:sys.exit(run(a.backend,a.logs))
    except (RuntimeError,ValueError,KeyError,OSError) as e:sys.exit(str(e))
