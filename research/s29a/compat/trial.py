# SPDX-License-Identifier: GPL-2.0-or-later
"""One fresh, local QEMU boot per observation. No shared working images."""
from cases import *
import os,re,mmap,shutil,time,subprocess,tempfile
from contextlib import contextmanager
sys.path[:0]=[str(ROOT/'research/s29/native'),str(ORG)]
from flow import coverage
from s14_native_play import disk,run,measure
libs=run.HOME/'local/usr/lib/x86_64-linux-gnu'
os.environ.update(LD_LIBRARY_PATH=f'{libs}:{libs}/pulseaudio',QEMU_AUDIO_DRV='none',SDL_AUDIODRIVER='dummy')

class VirtualFolder:
    """Redirect only the template's two disk images into anonymous memory.
    Host tools can open them as local regular files under the owning PID.
    """
    def __init__(self,folder,sd,cf):
        self.folder=folder
        self.images={key:Path(f'/proc/{os.getpid()}/fd/{fd.fileno()}')
                     for key,fd in (('sd.img',sd),('cf.img',cf))}
    def __truediv__(self,key):return self.images.get(key,self.folder/key)
    def __str__(self):return str(self.folder)
    def __fspath__(self):return str(self.folder)

@contextmanager
def fresh(workspace):
    with tempfile.TemporaryDirectory(dir=workspace,prefix='vm-') as t, \
         os.fdopen(os.memfd_create('sd.img'),'w+b') as sd, \
         os.fdopen(os.memfd_create('cf.img'),'w+b') as cf:
        yield VirtualFolder(Path(t),sd,cf)

def compile_cover(workspace):
    subprocess.run(['gcc','-Wall','-Werror','-O2','-fPIC','-shared','-fvisibility=hidden',
        '-I',str(run.HOME/'qemu-studio/include/qemu'),str(ROOT/'research/s29/native/cover.c'),
        '-o','cover.so'],check=True,cwd=workspace,env=dict(os.environ,TMPDIR=str(workspace)))

def image_ref(path):
    with path.open('rb') as f:
        off=int.from_bytes(f.read(512)[454:458],'little')*512
    return f'{path}@@{off}'

def inspect_disk(path):
    cmd=[run.MCOPY.parent/'mdir','-i',image_ref(path),'-b','-s','::DCIM']
    return sorted(subprocess.check_output(cmd).decode('utf-8','replace').splitlines())

def setup(folder,src,build,release,observer):
    (folder/'700D').mkdir()
    for item in ('ROM1.BIN','SFDATA.BIN'):
        shutil.copyfile(run.ROM/item,folder/'700D'/item)
    os.environ['QEMU_EOS_WORKDIR']=str(folder)
    run.make_card(folder,release)
    coverage(folder)
    shutil.copyfile(src/'cover.so',folder/'cover.so')
    if observer:
        d=folder/'SETTINGS'
        d.mkdir()
        (d/'JPWATCH.EN').write_bytes(b'1')
        disk(folder,'mcopy','-so',d,'::ML/')
        disk(folder,'mcopy','::ML/SETTINGS/JPWATCH.EN',folder/'enable.bin')
        need((folder/'enable.bin').read_bytes()==b'1','module enable')
    disk(folder,'mren','::DCIM','::QPREV')

def place(folder,workspace,label,paired,observer_file):
    files={}
    (folder/ALBUM).mkdir(parents=True)
    for ext in (['JPG','CR2'] if paired else ['JPG']):
        key=NAME+'.'+ext
        p=workspace/label/ALBUM/key
        files[key]=p
        shutil.copyfile(p,folder/ALBUM/key)
    disk(folder,'mcopy','-so',folder/'DCIM','::')
    ranges={}
    with (folder/'sd.img').open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as image:
        # Search the allocated file content only, not the multi-GiB zero tail.
        for key,p in files.items():
            data=p.read_bytes()
            pos=image.find(data,0,min(256<<20,len(image)))
            need(pos>0 and pos%512==0,'not contiguous '+key)
            ranges[key]=(pos,len(data))
            if p.suffix=='.CR2':
                (a,z)=parse(data)[0][0]
                need(data[a:a+2]==SOI and data[z-2:z]==EOI,'no preview')
                ranges['IFD0']=(pos+a,z-a)
        if observer_file:
            module=observer_file.read_bytes()
            pos=image.find(module,0,min(256<<20,len(image)))
            need(pos>0 and pos%512==0,'module location')
            ranges['jpwatch.mo']=(pos,len(module))
    return files,ranges

def filtered(log,lo,hi,ranges):
    data=re.sub(rb'\x1b\[[0-9;]*m',b'',os.pread(log.fileno(),hi-lo,lo))
    lines=[x for x in data.splitlines() if any(k in x for k in (b'[SDIO] Command',b'[SDIO] Reading'))]
    events=re.findall(rb'\[S29\] ([\w.-]+)',data)
    return dict(reads=measure(b'\n'.join(lines),ranges),
                points=[x.decode() for x in events],
                jpeg_mode=[v.decode() for v in re.findall(rb'\[JP51\] at ImgPlayDr.*?\[0xC0E00004\] <- (0x\w+)',data)],
                assertion=b'IsSuiteSignature' in data)

def observe(folder,ranges,stock,action,out,result,ram):
    args=[run.STUDIO_QEMU,'-M','700D,firmware=boot='+str(int(not stock)),
          '-drive',f'if=sd,file={ram},format=raw','-drive',f'if=ide,file={folder/"cf.img"},format=raw,snapshot=on',
          '-serial','null','-nic','none','-monitor','stdio','-display','none','-d','sdcf','-plugin','./cover.so']
    with os.fdopen(os.memfd_create('700d-compat'), 'w+b') as log,subprocess.Popen(args,cwd=folder,stdin=subprocess.PIPE,
          stdout=subprocess.DEVNULL,stderr=log,env=dict(os.environ,TMPDIR=str(folder))) as proc:
        try:
            def size():return os.fstat(log.fileno()).st_size
            def mode():
                run.send(proc,'pmemsave 0x2658c 4 mode.raw')
                run.frame(proc,folder)
                return int.from_bytes((folder/'mode.raw').read_bytes(),'little')
            run.start_camera(proc,folder,log,False)
            time.sleep(2.4)
            result['standby_mode']=mode()
            need(result['standby_mode']==0,'not standby')
            n=size()
            initial=os.pread(log.fileno(),n,0)
            result['autoexec_started']=b'Now jump to AUTOEXEC.BIN' in initial
            need(result['autoexec_started']!=stock,'boot mode mismatch')
            result['startup']=filtered(log,0,n,ranges)
            need({'Init.Decode','Init.Encode'}<=set(result['startup']['points']),'coverage markers')
            run.send(proc,'log sdcf,io_quick')
            time.sleep(.5)
            a=size()
            result['idle']=filtered(log,n,a,ranges)
            if action=='play':
                run.press(proc,'p',1.5)
            else:
                run.press(proc,'m',.95)
                for _ in range(5): run.press(proc,'left',.45)
                run.press(proc,'down',.6)
                before=run.frame(proc,folder)
                run.save_png(before,out/'selected.png')
                pos=(425*720+700)*3
                result['selected']=sha(before)
                need(before[pos+2]>=145 and before[pos+1]<=140 and before[pos]<=80,'wrong Resize row')
                # Only request entry into the editor. Never confirm a save.
                b=size()
                result['menu']=filtered(log,a,b,ranges)
                a=b
                run.press(proc,'spc',1.5)
                after=run.frame(proc,folder)
                result['after_set']=sha(after)
                run.save_png(after,out/'after.png')
            # SDIO may be much slower on the host disk under parallel
            # simulation. Wait for the decoder entry rather than assuming
            # it has been reached by a fixed wall-clock deadline.
            end=time.monotonic()+24
            lo=a
            while time.monotonic()<end:
                hi=size()
                if b'[S29] Dec.PackStart' in os.pread(log.fileno(),hi-lo,lo):
                    break
                lo=max(a,hi-64)
                time.sleep(.3)
            time.sleep(2.0)
            result['final_mode']=mode()
            last=run.frame(proc,folder)
            result['last_frame']=sha(last)
            run.save_png(last,out/'final.png')
            b=size()
            run.send(proc,'log sdcf')
            run.press(proc,'f10',.4)
            need(proc.wait(timeout=15)==0,'failed orderly shutdown')
            result['activity']=filtered(log,a,b,ranges)
            result['shutdown']=filtered(log,b,size(),ranges)
        except Exception:
            print('camera tail',os.pread(log.fileno(),670,max(0,size()-670)).decode('utf-8','replace'))
            raise
        finally:
            if proc.poll() is None:proc.kill()

def trial(workspace,out,build,release,observer,label,paired,action):
    out.mkdir(parents=True,exist_ok=False)
    result=dict(build=build,observer_enabled=observer,variant=label,paired=paired,action=action,
                autoexec=None if build=='stock' else sha((release/'autoexec.bin').read_bytes()),
                jpwatch=sha((release/'ML/modules/jpwatch.mo').read_bytes()) if observer else None)
    with fresh(workspace) as folder:
        setup(folder,workspace,build,release,observer)
        files,ranges=place(folder,workspace,label,paired,release/'ML/modules/jpwatch.mo' if observer else None)
        result['lengths']={k:v[1] for k,v in ranges.items()}
        ram=folder/'sd.img'
        result['initial_files']=inspect_disk(ram)
        observe(folder,ranges,build=='stock',action,out,result,ram)
        result['final_files']=inspect_disk(ram)
        result['added_files']=sorted(set(result['final_files'])-set(result['initial_files']))
        result['verified']={}
        for key,src in files.items():
            disk(folder,'mcopy','::'+str(ALBUM/key),folder/key)
            data=(folder/key).read_bytes()
            need(data==src.read_bytes(),'source changed')
            result['verified'][key]=sha(data)
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print('observed',out.name,result['activity']['reads'],result['final_mode'],flush=True)
    return result
