"""Two simulated boots: physical USB permissions and reset. No actual PTP wire."""
from pathlib import Path
import sys,os,hashlib,tempfile,subprocess,struct,time,json
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'emulation'))
import run
from s4_reboot import virtual_body
from s8_detect import home_accent

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    libs=run.HOME/"local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio",QEMU_AUDIO_DRV="none",SDL_AUDIODRIVER="dummy")
    build=root/'build/700D.115-s29b'
    pkg=Path((Path.home()/'ml700d-work/s29b.path').read_text().strip())/'platform/700D.115/build'
    binary=digest(build/'autoexec.bin')
    assert binary==digest(pkg/'zip/autoexec.bin')
    out=root/'private/organization/link-tests/ptp'/f"boot-{binary[:8]}"
    out.mkdir(parents=True,exist_ok=True)
    print("Test",binary,flush=True)
    names=['sl_access','sl_epoch','sl_since','sl_held','sl_set_key','sl_registration','battery_level_bars',
           'ML_CARD','SHOOTING_CARD','sl_register','__ptp_register_handler_veneer','ptp_handler_0x9997']
    addrs={}
    for row in subprocess.check_output(['arm-none-eabi-nm',pkg/'magiclantern'],text=True).splitlines():
        v=row.split()
        if len(v)==3 and v[2] in names:addrs[v[2]]=int(v[0],16)
    assert len(addrs)==len(names)
    entry=addrs.pop('sl_register')
    branch=addrs.pop('__ptp_register_handler_veneer')
    callback=addrs.pop('ptp_handler_0x9997')
    # Temporary virtual media are destroyed on return. Never point at a real card.
    run.HOME=out
    data={}
    with virtual_body(build) as folder:
        args=[run.STUDIO_QEMU, "-M", "700D,firmware=boot=1",
            "-drive","if=sd,file=sd.img,format=raw",
            "-drive","if=ide,file=cf.img,format=raw,snapshot=on",
            "-serial","null","-nic","none","-monitor","stdio","-display","none"]
        # Only the Studio registration routine, not the Canon ROM.
        args+=['-d','in_asm,cpu','-dfilter',f'0x{entry:x}+0x1c,0x{branch:x}+0x8','-D','register.log']
        for n in (1,2):
            with tempfile.TemporaryFile(dir=folder) as log,subprocess.Popen(args,cwd=folder,stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,stderr=log) as p:
                def snap(label,expected):
                    for k,a in addrs.items():run.send(p,f'pmemsave 0x{a:x} 4 {k}.raw')
                    frame=run.frame(p,folder)
                    run.save_png(frame,out/(label+".png"))
                    row={k:int.from_bytes((folder/(k+'.raw')).read_bytes(),'little') for k in addrs}
                    print(label,row,flush=True)
                    data[label]=row
                    assert not row['sl_held'] and not row['sl_set_key']
                    assert row['ML_CARD']==row['SHOOTING_CARD']
                    assert row['sl_access']==expected
                    return frame
                def key(k,delay=.55):
                    run.press(p,k,delay)
                try:
                    run.start_camera(p,folder,log,False)
                    time.sleep(2)
                    home_accent(snap(f'boot{n}',0))
                    trace=(folder/'register.log').read_text(errors='replace')
                    (out/f'register{n}.log').write_text(trace)
                    call=f'R00=00009997 R01={callback:08x} R02=00000000'
                    assert call in trace and 'R00=00000000' in trace.split(call)[-1], trace
                    print('PASS Studio serial ABI registration, opcode 0x9997, exact handler and return 0')
                    key('delete',1.4)
                    key('left',1)
                    key('left')
                    key('left')
                    snap('debug'+str(n),0)
                    for _ in range(int(sys.argv[1]) if len(sys.argv)>1 else 3):key('down')
                    snap('off'+str(n),0)
                    if n==1:
                        key('bracket_right')
                        snap('wheel',0)
                        key('bracket_left',.9)
                        snap('wheel-back',0)
                        key('spc',1.2)
                        snap('read',1)
                        key('spc',1)
                        snap('upload',2)
                        assert data['upload']['sl_epoch']!=data['read']['sl_epoch'] and data['read']['sl_epoch']>0
                        key('spc',1)
                        snap('off',0)
                        key('spc',1)
                        snap('readagain',1)
                    key('delete',1.4)
                    snap(f'home{n}',2-n)
                    key('f10',.4)
                    assert p.wait(timeout=15)==0
                finally:
                    if p.poll() is None:p.kill()
    (out/'states.json').write_text(json.dumps(dict(autoexec=binary,states=data),indent=2))
    print("PASS two boots, dial does not authorize, SET changes grants, permission survives menu close only")
if __name__=='__main__':main()
