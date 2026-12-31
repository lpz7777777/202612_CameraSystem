"""Offline: Python client to compiled updater. No mounted media."""
from pathlib import Path
import sys, tempfile, os, shutil, subprocess, ctypes, json, struct
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'studio-link'))
import link_client as c
import trial
import note_trial
from contextlib import nullcontext
from transport._wire import validate
tree=Path((Path.home()/'ml700d-work/s29b.path').read_text().strip())
class Mock:
    writable=False
    token=19
    def exchange(self,args,phase,data):
        validate(args,phase,data)
        cmd,i,off,n,t=args
        def obj(x):return (0x2001,[],json.dumps(x).encode())
        if cmd==1:
            return obj(dict(magic='SLK1',build='S29.2',token=self.token,write=int(self.writable),
                            ttl=500,battery=2,busy=0,queued=0,error=0,received=lib.received()))
        assert t==self.token
        if cmd in (4,5):
            assert self.writable
            return (0x2001 if lib.chunk(cmd,i,off,n,data) else 0x2002,[],b'')
        f=card/(c.MAP.get(i) or logmap.get(i) or 'ML/LINK/INBOX.PKG')
        if cmd==2:return obj(dict(size=f.stat().st_size if f.is_file() else 0,exists=int(f.is_file())))
        with f.open('rb') as fp:
            fp.seek(off);return 0x2001,[],fp.read(n)
def reject(task,reason):
    try:task()
    except RuntimeError:pass
    else:raise AssertionError(reason)
def file_check(d):
    for k,v in d.items():
        assert (card/c.MAP[k]).read_bytes()==v,k
def upload(data):
    assert lib.chunk(5,0,0,0,b'')
    for pos in range(0,len(data),16384):
        part=data[pos:pos+16384]
        assert lib.chunk(4,len(data),pos,len(part),part)

logmap=dict(c.logs())
with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp);os.chdir(tmp)
    src=tree/'src'
    assert (src/'studio_update.inc').read_bytes()==(root/'firmware/link/update/studio_update.inc').read_bytes()
    subprocess.run(['gcc','-shared','-O2','-fPIC','-D_GNU_SOURCE','-Wall','-Werror','-Wno-unused-function',
       '-I',src,Path(__file__).with_name('host.c'),src/'sl_digest.c','-o',tmp/'firmware.so'],check=True)
    lib=ctypes.CDLL(str(tmp/'firmware.so'))
    lib.chunk.argtypes=[ctypes.c_uint]*4+[ctypes.c_void_p]
    c.HOME=tmp/'PC';card=tmp/'B:'
    shutil.copytree(c.RELEASE,card)
    shutil.copyfile(root/'private/organization/s29a-field/card/ML/FILM/S28.LOG',card/logmap[1])
    device=Mock();client=c.Session(device)
    offline=c.control('offline')['rows']
    assert len(offline)==5 and offline[1]['play']['resumes']==1
    assert c.connected(client,'logs')['rows'][-5:]==offline
    assert not c.connected(client,'compare')['changes']
    reject(lambda:c.connected(client,'program'),'write not allowed')
    device.token=1
    reject(client.status,'token changed')
    print('PASS USB parser 11 rows, 5 matching field results, backup, compare, read-only and lease')
    device.writable=True;client=c.Session(device)
    final=c.local_release(None)
    trial.run(lambda:nullcontext(c.Session(device)))
    assert not lib.received() and not (card/'ML/LINK/INBOX.PKG').exists()
    upload(trial.payload(final))
    assert lib.attempt(0,0)==6
    reject(lambda:trial.run(lambda:nullcontext(c.Session(device))),'do not remove existing private file')
    reject(lambda:client.upload(trial.payload(final)),'do not stage foreign model')
    assert (card/'ML/LINK/INBOX.PKG').read_bytes()==trial.payload(final)
    file_check(final)
    print('PASS split non-installable trial, prefix readback, cleanup, stale slot preserved')
    assert lib.chunk(5,0,0,0,b'')
    for action,expected in [('mark',note_trial.packages()[1]),('restore',final)]:
        report=note_trial.step(client,action)
        assert report['id']==1018 and lib.attempt(0,0)==3
        shown=ctypes.create_string_buffer(32)
        lib.get_code(shown)
        assert shown.raw[:6].hex()==report['code']
        assert lib.attempt(1,0)==5
        file_check(expected)
        lib.power_cycle()
    assert note_trial.step(client,'finish')['empty']
    assert not (card/'ML/LINK/INBOX.PKG').exists()
    file_check(final)
    print('PASS single 1018 install, cold reboot, restore, verified empty slot and 37 originals')
    orig=final.copy()
    for i in (1000,1001,1018):
        orig[i]=orig[i]+b'previous'
        (card/c.MAP[i]).write_bytes(orig[i])
    result=c.connected(client,'program')
    assert result['code']
    file_check(orig)
    assert lib.attempt(0,0)==3
    digest=ctypes.create_string_buffer(32);lib.get_code(digest)
    assert result['code']==digest.raw[:6].hex()
    print('PASS staged readback and 12-digit code, originals unchanged before SET')
    for reason in range(1,4):
        lib.lock(reason)
        assert lib.attempt(1,0)==7 and not lib.chunk(5,0,0,0,b'')
        lib.lock(0)
    p=card/'ML/FILM/Q0000064.PND';p.write_bytes(b'test')
    assert lib.attempt(1,0)==7;p.unlink()
    for j in range(1,7):
        assert lib.attempt(1,j)==9,j
        file_check(orig)
    assert lib.attempt(1,0)==5
    file_check(final)
    assert lib.attempt(1,0)==6
    restore=c.connected(client,'restore',result['path'])
    assert lib.attempt(0,0)==3 and lib.attempt(1,0)==5
    file_check(orig)
    print('PASS busy, battery, review, pending, six rename failure rollbacks, install, stale source, restore')
    payload=c.bundle(orig,final,{1000,1001,1018})
    assert lib.chunk(5,0,0,0,b'')
    assert not lib.chunk(4,len(payload),1,16,payload[1:17])
    assert lib.chunk(4,len(payload),0,16,payload[:16])
    assert not lib.chunk(4,len(payload),0,16,payload[:16])
    assert lib.attempt(0,0)==6
    broken=bytearray(payload);broken[-1]^=1;upload(bytes(broken))
    assert lib.attempt(0,0)==6
    for offset,word in [(4,0),(12,0xffffffff),(16,1019),(16,3333),(20,0xffffffff),(16+76,1018)]:
        tamper=bytearray(payload[:-32]);struct.pack_into('<I',tamper,offset,word)
        upload(bytes(tamper)+c.sha(tamper))
        assert lib.attempt(0,0)==6
    upload(payload);assert lib.attempt(0,0)==3
    changed=bytearray(payload[:-32]);changed[-1]^=1
    upload(bytes(changed)+c.sha(changed))
    assert lib.attempt(1,0)==6
    file_check(orig)
    print('PASS offset, duplicate, torn upload, changed digest, invalid model/count/ID/length/order, confirmation invalidation')
    print('PASS Studio Link round trip')
