#!/usr/bin/env python3
"""QEMU 700D: observe Canon's own PLAY accesses on local disposable copies."""
from pathlib import Path
import os,sys,hashlib,re,subprocess,tempfile,time,mmap,json
from flow import coverage
ROOT=Path(__file__).resolve().parents[3]
ORG=ROOT/'private/organization'
sys.path.insert(0,str(ORG))
from s14_native_play import run,virtual_body,disk,require,measure
HERE=ORG/'s29-tests/native'
CARD=ORG/'s28-field/card'
N=3172
ALBUM=Path('DCIM/100CANON')
libs=run.HOME/'local/usr/lib/x86_64-linux-gnu'
os.environ.update(LD_LIBRARY_PATH=f'{libs}:{libs}/pulseaudio',QEMU_AUDIO_DRV='none',SDL_AUDIODRIVER='dummy')

def test(case,build,editor=None):
    stock=build=='stock'
    release=run.BUILDS['s28' if stock else build]
    with virtual_body(release) as folder:
        coverage(folder)
        plugin_headers=run.HOME/'qemu-studio/include/qemu'
        subprocess.run(['gcc','-Wall','-Werror','-O2','-fPIC','-shared','-fvisibility=hidden',
                        '-I',str(plugin_headers),str(Path(__file__).with_name('cover.c')),
                        '-o','cover.so'],check=True,cwd=folder)
        result=dict(build=build,case=case,autoexec=None if stock else hashlib.sha256((release/'autoexec.bin').read_bytes()).hexdigest())
        disk(folder,"mren","::DCIM","::QPREV")
        (folder/ALBUM).mkdir(parents=True)
        paths,blocks={},{}
        for ext in {'empty':(), 'pair':('JPG','CR2'),'jpeg':('JPG',),'base':('JPG',)}[case]:
            p=ALBUM/f'IMG_{N}.{ext}'
            src=(CARD/'ML/FILM/BACKUP'/ALBUM.name/p.name if case=='base' else CARD/p)
            data=src.read_bytes()
            (folder/p).write_bytes(data)
            paths[p]=src
            if ext=='CR2':
                start=int.from_bytes(data[98:102],'little')
                length=int.from_bytes(data[122:126],'little')
                assert data[start:start+2]==b'\xff\xd8' and data[start+length-2:start+length]==b'\xff\xd9'
        disk(folder,'mcopy','-so',folder/'DCIM','::')
        with (folder/'sd.img').open('rb') as sd,mmap.mmap(sd.fileno(),0,access=mmap.ACCESS_READ) as img:
            for p,src in paths.items():
                data=src.read_bytes()
                pos=img.find(data)
                require(pos>0 and not pos%512 and img.find(data,pos+1)<0,'unique and contiguous source')
                blocks[p.name]=(pos,len(data))
                if p.suffix=='.CR2':
                    blocks['IFD0']=(pos+start,length)
        args=[run.STUDIO_QEMU,'-M','700D,firmware=boot='+str(int(not stock)),'-drive','if=sd,file=sd.img,format=raw',
            '-drive','if=ide,file=cf.img,format=raw,snapshot=on','-serial','null','-nic','none',
            '-monitor','stdio','-display','none','-d','sdcf','-plugin','./cover.so']
        with tempfile.TemporaryFile() as log,subprocess.Popen(args,cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=log) as proc:
            try:
                run.start_camera(proc,folder,log,False)
                time.sleep(2.5)
                def mode():
                    run.send(proc,"pmemsave 0x2658c 4 mode.raw")
                    run.frame(proc,folder)
                    return int.from_bytes((folder/'mode.raw').read_bytes(),'little')
                before=mode()
                require(before==0,'not standby')
                init=os.fstat(log.fileno()).st_size
                result['early']=re.findall(r'\[S29\] (\S+)',os.pread(log.fileno(),init,0).decode('utf8','replace'))
                booted=b'Now jump to AUTOEXEC.BIN' in os.pread(log.fileno(),init,0)
                require(booted!=stock,'boot control')
                run.send(proc,'log sdcf,io_quick')
                time.sleep(.55)
                p1=os.fstat(log.fileno()).st_size
                if editor:editor(proc,folder)
                else:run.press(proc,'p',3.0)
                after=mode()
                p2=os.fstat(log.fileno()).st_size
                run.send(proc,'log sdcf')
                run.press(proc,'f10',.4)
                require(proc.wait(timeout=12)==0,'exit')
                result.update(mode=[before,after],file_lengths={k:v[1] for k,v in blocks.items()})
                for start_at,end_at,tag in [(init,p1,'idle'),(p1,p2,'play')]:
                    data=os.pread(log.fileno(),end_at-start_at,start_at)
                    data=re.sub(rb'\x1b\[[0-9;]*m',b'',data)
                    lines=[ln for ln in data.splitlines() if any(x in ln for x in (b'[S29]',b'[CHSW',b'[JP51',b'[EDMAC#',b'GUI_SWITCH',b'[SDIO] Command',b'[SDIO] Reading'))]
                    reads=measure(b'\n'.join(lines),blocks)
                    points=[]
                    for line in lines:
                        s=line.decode('utf8','replace')
                        label=re.search(r'\[S29\] ([A-Za-z0-9.-]+)',s)
                        if label:points.append(label[1])
                        if 'GUI_SWITCH' in s:points.append('GUI_SWITCH')
                        m=re.search(r'\[CHSW\] at (\S+?):.*: (RAM -> RD#\d+ -> <\d+>|<\d+> -> WR#\d+ -> RAM)',s)
                        if m:points.append(f'CHSW {m[1]} {m[2]}')
                        m=re.search(r'\[JP51\] at (\S+?):.*\[0xC0E0(000[04])\] <- (0x\w+)',s)
                        if m:points.append(f'JP51 {m[1]} {"mode" if m[2]=="0004" else "control"} {m[3]}')
                        m=re.search(r'\[EDMAC#(\d+)\] Starting transfer (from|to) 0x[0-9A-F]+ \w+ (<\d+>), (.*), flags=',s)
                        if m:points.append(f'EDMAC {"R" if m[2]=="from" else "W"}{m[1]} {m[3]} {m[4]}')
                    result[tag]=dict(reads=reads,trace=points)
            finally:
                if proc.poll() is None:proc.kill()
        for p,src in paths.items():
            disk(folder,'mcopy','::'+str(p),folder/p.name)
            require((folder/p.name).read_bytes()==src.read_bytes(),'simulation changed source')
        HERE.mkdir(exist_ok=True,parents=True)
        label=build+'-'+(editor.__name__ if editor else case)
        (HERE/f'{label}.json').write_text(json.dumps(result,indent=2)+'\n')
        idle,play=result['idle'],result['play']
        print(build,case,'mode',before,after,'early',result['early'],'idle',idle)
        print('media',play['reads'])
        print('sequence',' | '.join(play['trace']))
        if editor:
            print('PASS read-only editor observation, source intact',label)
            return
        require(before==0 and after==1,'not in Canon playback')
        require({'Init.Decode','Init.Encode'}<=set(result['early']),'coverage control')
        require(play['trace'].count('GUI_SWITCH')==1,'one PLAY action')
        require(not idle['reads'] and 'Dec.Request' not in idle['trace'],'idle control')
        if case=='empty':
            require(not play['reads'] and 'Dec.Request' not in play['trace'],'empty control')
        else:
            target='IFD0' if case=='pair' else f'IMG_{N}.JPG'
            require(play['reads'][target]['unique']==blocks[target][1],'complete data')
            if case=='pair':require(f'IMG_{N}.JPG' not in play['reads'],'paired source')
            for marker in ['Dec.Request','Dec.ConnectRead5','CHSW ImgPlayDr RAM -> RD#25 -> <5>']:
                require(marker in play['trace'],'missing host trace '+marker)
        print('PASS PLAY virtual case',build,case,'unchanged',len(paths))
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('case',choices=['empty','base','jpeg','pair'])
    ap.add_argument('build',choices=['stock','s28'])
    args=ap.parse_args()
    test(args.case,args.build)
