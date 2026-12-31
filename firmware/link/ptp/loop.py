"""Isolated simulated wire to real ARM callback to virtual 700D FAT and updater."""
from pathlib import Path
import sys,os,hashlib,tempfile,subprocess,struct,time,json,shutil
here=Path(__file__).resolve().parent
root=here.parents[2]
sys.path[:0]=[str(root/'emulation'),str(root/'studio-link')]
import run,link_client
from s4_reboot import virtual_body
sha=lambda b:hashlib.sha256(b).hexdigest()
prod=root/'build/700D.115-s29b'
src_marker=Path.home()/'ml700d-work/s29b.path'
src=Path(src_marker.read_text().strip())
out=root/'private/organization/link-tests/ptp'/('loop-'+sha((prod/'autoexec.bin').read_bytes())[:8])
out.mkdir(parents=True,exist_ok=True)
ids=(1000,1001,1018)
def build(tmp):
    tree=tmp/'test'
    shutil.copytree(src,tree,symlinks=True)
    for rel in ['studio_link.inc','studio_link_io.inc','studio_update.inc']:
        source=here/rel if 'link' in rel else here.parent/'update'/rel
        assert source.read_bytes()==(tree/'src'/rel).read_bytes(),rel
    p=tree/'src/menu.c'
    shutil.copyfile(here/'camera_test.h',tree/'src/camera_test.h')
    template='#include "studio_link.inc"'
    assert p.read_text().count(template)==1
    p.write_text(p.read_text().replace(template,template+'\n#define SL_EMULATED_TRANSPORT\n#include "camera_test.h"'))
    platform=tree/'platform/700D.115'
    os.environ.update(SOURCE_DATE_EPOCH='1797908400',TZ='UTC',PYTHONDONTWRITEBYTECODE='1')
    cmd=['make','-j4','CONFIG_QEMU=n','VERSION=700D.115-S29.2','ARM_BINPATH='+os.environ['ARM_BINPATH']]
    with (out/'fixture-build.log').open('w') as f:subprocess.run(cmd,cwd=platform,stdout=f,stderr=subprocess.STDOUT,check=True)
    pkg=platform/'build'
    card=tmp/'payload'
    shutil.copytree(prod,card)
    for k in (1000,1001):
        rel=link_client.MAP[k]
        shutil.copyfile(pkg/'zip'/rel,card/rel)
    (card/link_client.MAP[1018]).write_bytes(b'Virtual card before update\n')
    orig={k:(card/link_client.MAP[k]).read_bytes() for k in ids}
    dest={k:(prod/link_client.MAP[k]).read_bytes() for k in ids}
    assert all(orig[k]!=dest[k] for k in ids)
    payload=link_client.bundle(orig,dest,set(ids))
    (card/'ML/TARGET.PKG').write_bytes(payload)
    testlog=b'USB log 700D 1234'
    assert len(testlog)==17
    (card/'ML/FILM/S28.LOG').write_bytes(testlog)
    syms={}
    for line in subprocess.check_output(['arm-none-eabi-nm','-S',pkg/'magiclantern'],text=True).splitlines():
        s=line.split()
        if len(s)==4 and s[2] in 'bBdD':syms[s[3]]=(int(s[0],16),int(s[1],16))
    return card,orig,dest,payload,testlog,syms

def main():
    libs=run.HOME/'local/usr/lib/x86_64-linux-gnu'
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",QEMU_AUDIO_DRV='none',SDL_AUDIODRIVER='dummy')
    with tempfile.TemporaryDirectory(prefix='studio-ptp-') as tmp:
        tmp=Path(tmp)
        print('Building throwaway ARM fixture',flush=True)
        card,orig,dest,payload,testlog,syms=build(tmp)
        print('Payload',len(payload),sha(payload),'confirm',payload[-32:-26].hex(),flush=True)
        result=dict(source={k:sha(v) for k,v in orig.items()},destination={k:sha(v) for k,v in dest.items()},
                    package=sha(payload),size=len(payload),check=payload[-32:-26].hex(),states={})
        run.HOME=tmp
        with virtual_body(card) as folder:
            args=[run.STUDIO_QEMU,"-M","700D,firmware=boot=1",
                "-drive","if=sd,file=sd.img,format=raw","-drive","if=ide,file=cf.img,format=raw,snapshot=on",
                "-serial","null","-nic","none","-monitor","stdio","-display","none"]
            with tempfile.TemporaryFile(dir=folder) as log,subprocess.Popen(args,cwd=folder,stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,stderr=log) as proc:
                def read(keys):
                    for k in keys:
                        a,n=syms[k]
                        run.send(proc,f'pmemsave 0x{a:x} {n} {k}.raw')
                    frame=run.frame(proc,folder)
                    values={k:(folder/(k+'.raw')).read_bytes() for k in keys}
                    return frame,{k:(int.from_bytes(v,'little') if len(v)<=4 else v) for k,v in values.items()}
                def wait(label,condition):
                    start=time.monotonic()
                    while True:
                        frame,v=read(['t_step','t_error','t_reply','t_pos','t_chunks','sl_state','sl_access'])
                        if v['t_error'] or condition(v) or time.monotonic()-start>32:break
                        time.sleep(.18)
                    frame,v=read(list(v)+['t_sha','t_json','t_packets','sl_code','sl_rx','sl_total','battery_level_bars'])
                    run.save_png(frame,out/(label+'.png'))
                    print(label,v['t_step'],v['t_error'],hex(v['t_reply']),v['t_pos'],'state',v['sl_state'],
                          'status',v['t_json'].split(b'\0')[0][:125],flush=True)
                    v['t_json']=v['t_json'].split(b'\0')[0].decode()
                    v['t_sha']=v['t_sha'].hex()
                    v['sl_code']=v['sl_code'].hex()
                    result['states'][label]=v
                    (out/'stages.json').write_text(json.dumps(result,indent=2))
                    assert not v['t_error'] and condition(v),v
                    return v
                def key(k,t=.65):run.press(proc,k,t)
                try:
                    run.start_camera(proc,folder,log,False);time.sleep(2.2)
                    v=wait('start',lambda v:v['t_step']==1)
                    assert json.loads(v['t_json'])['token']==0
                    key('delete',1.4);key('left',1);key('left');key('left')
                    for _ in range(3):key('down')
                    key('spc',1.1)
                    v=wait('read',lambda v:v['t_step']==2)
                    assert v['t_sha']==sha(testlog) and json.loads(v['t_json'])['write']==0
                    key('spc',1)
                    v=wait('upload',lambda v:v['t_step']==5)
                    assert v['t_sha']==sha(payload) and v['sl_rx']==len(payload) and v['sl_state']==1
                    assert json.loads(v['t_json'])['received']==len(payload)
                    key('down')
                    key('spc',1)
                    v=wait('check',lambda v:v['sl_state'] not in (1,2))
                    assert v['sl_state']==3 and v['sl_code']==payload[-32:].hex() and not v['sl_access']
                    key('spc',1)
                    v=wait('apply',lambda v:v['sl_state'] not in (3,4))
                    assert v['sl_state']==5
                    key('f10',.4)
                    assert proc.wait(timeout=15)==0
                finally:
                    if proc.poll() is None:proc.kill()
            # Boot from the just-updated old virtual FAT, not an image made
            # afresh from the new package. Verify the actual new ELF's grant.
            compiled=src/'platform/700D.115/build'
            assert (compiled/'zip/autoexec.bin').read_bytes()==dest[1000]
            released={}
            for line in subprocess.check_output(['arm-none-eabi-nm',compiled/'magiclantern'],text=True).splitlines():
                s=line.split()
                if len(s)==3 and s[2] in ['sl_access','sl_rx','sl_total','sl_registration','sl_state']:
                    released[s[2]]=int(s[0],16)
            assert len(released)==5
            with tempfile.TemporaryFile(dir=folder) as log,subprocess.Popen(args,cwd=folder,stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,stderr=log) as proc:
                try:
                    run.start_camera(proc,folder,log,False)
                    time.sleep(2)
                    for k,a in released.items():run.send(proc,f'pmemsave 0x{a:x} 4 fresh-{k}.raw')
                    run.save_png(run.frame(proc,folder),out/'restarted.png')
                    row={k:int.from_bytes((folder/('fresh-'+k+'.raw')).read_bytes(),'little') for k in released}
                    assert not any(row.values()),row
                    print('Rebooted same virtual card',row,flush=True)
                    result['reboot']=row
                    run.press(proc,'f10',.4)
                    assert proc.wait(timeout=15)==0
                finally:
                    if proc.poll() is None:proc.kill()
            sd=folder/'sd.img'
            with sd.open('rb') as f:offset=int.from_bytes(f.read(512)[454:458],"little")*512
            results=tmp/'verify';results.mkdir()
            def pull(path):
                subprocess.run([run.MCOPY,'-i',f'{sd}@@{offset}','-os','::'+path,results],check=True)
            pull('ML/LINK')
            backs=list((results/'LINK').glob('U*'))
            assert len(backs)==1
            assert (results/'LINK/INBOX.PKG').read_bytes()==payload
            for k in ids:
                pull(link_client.MAP[k])
                assert (backs[0]/f'O{k:04d}.BIN').read_bytes()==orig[k],k
                final=next(p for p in results.iterdir() if p.name.lower()==Path(link_client.MAP[k]).name.lower())
                assert final.read_bytes()==dest[k],k
            result['verified']={'backup':list(ids),'installed':list(ids),'inbox':True}
            (out/'stages.json').write_text(json.dumps(result,indent=2))
            print('PASS simulated transport + real ARM callbacks, virtual FAT, install, readback and backups',flush=True)
if __name__=='__main__':main()
