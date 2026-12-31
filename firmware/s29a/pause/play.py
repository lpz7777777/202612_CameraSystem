#!/usr/bin/env python3
"""Exercise the uninstrumented 700D release on a disposable QEMU FAT image.

WSL, project root: source ~/ml700d-work/env.sh
python3 -Bu firmware/s29a/pause/play.py baseline play halt cancel jpg raw
No GUI, firmware patches, ROM writes, physical card or remote service.
"""
import hashlib
import json
import mmap
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

from elftools.elf.elffile import ELFFile

root = Path(__file__).resolve().parents[3]
work = root/'private/organization'
out = work/'s29a-tests/pause'
out.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(root/'emulation'))
import run
from s4_reboot import virtual_body

libs = run.HOME/'local/usr/lib/x86_64-linux-gnu'
os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", QEMU_AUDIO_DRV="none",
                  SDL_AUDIODRIVER="dummy", TMPDIR=str(out), PYTHONDONTWRITEBYTECODE='1')
tempfile.tempdir = str(out)
run.HOME = Path('/dev/shm') if shutil.disk_usage('/dev/shm').free>1024**3 else out
BASE = work/'s28-field/card'
ORIG = BASE/'ML/FILM/BACKUP/100CANON'
ALBUM = 'DCIM/100CANON'
FILM = 'ML/FILM'
NUM = 3172
JPG, RAW = [f'IMG_{NUM}.{x}' for x in ('JPG','CR2')]
PND = 'Q0000001.PND'
ARGS = [run.STUDIO_QEMU, '-M', '700D,firmware=boot=1',
        '-drive', 'if=sd,file=sd.img,format=raw',
        '-drive', 'if=ide,file=cf.img,format=raw,snapshot=on',
        '-serial','null','-nic','none','-monitor','stdio','-display','none']


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fnv(data):
    h=2166136261
    for x in data:
        h=((h^x)*16777619)&0xffffffff
    return h


def fingerprint(data):
    pos = (len(data)//2)&~511
    return fnv(data[pos:pos+512]+data[-512:])


def ticket():
    # Rebuild the retired PND from the actual backup and sequence in S28.LOG.
    jpg, raw = [(ORIG/name).read_bytes() for name in (JPG, RAW)]
    assert 'job=0x28fb ' in (BASE/FILM/'S28.LOG').read_text().splitlines()[0]
    lut, codec = [fnv((BASE/FILM/name).read_bytes()) for name in ('01.BIN','JSTREAM.MO')]
    data = struct.pack('<9I32s7I',0x31514c53,2,1,1,1,len(jpg),fnv(jpg[:1024]),
                       len(raw),fnv(raw[:4096]),f'B:/{ALBUM}/{JPG}'.encode(),
                       0,0,0x28fb,lut,codec,fingerprint(jpg),fingerprint(raw))
    return data+struct.pack('<I',fnv(data))


def simulate(case):
    assert case in ('baseline','play','halt','cancel','jpg','raw','cr2','repeat')
    baseline = case=='baseline'
    release = 's28' if baseline else 's29a'
    build = root/f'build/700D.115-{release}'
    tree = Path((Path.home()/f'ml700d-work/{release}.path').read_text().strip())
    elf = tree/'platform/700D.115/build'
    assert digest(elf/'autoexec.bin') == digest(build/'autoexec.bin')
    for name in ('01.BIN','JSTREAM.MO'):
        assert digest(BASE/FILM/name) == digest(build/FILM/name)
    with (elf/'magiclantern').open('rb') as f:
        syms = {s.name:(s['st_value'],s['st_size'])
                for s in ELFFile(f).get_section_by_name('.symtab').iter_symbols()
                if s.name and (s['st_size']==4 or s.name=='allocators')}
    names=('lab_running lab_paused gui_state cr_progress studio_lab_progress studio_rt_spare_bytes '
           'studio_rt_pool_peak studio_rt_denied studio_lab_state last_error ml_started '
           'lab_cancel lab_head lab_tail q_review lab_error lab_wait').split()
    if not baseline:
        names.extend('studio_lab_play_'+k for k in ('drops','resumes','refused','bytes'))
    req={name:syms[name] for name in names}
    assert syms['allocators'][1]==336
    req.update(allocators=syms['allocators'],mode=(0x2658C,4))
    report={'case':case, 'build':release, 'autoexec':digest(build/'autoexec.bin'),
            'photo':NUM, 'states':[], 'checks':{}}
    def update():
        (out/f'{case}.json').write_text(json.dumps(report,indent=2)+'\n')
    print('BEGIN',case,report['autoexec'],flush=True)
    with virtual_body(build) as folder:
        disk=folder/'sd.img'
        assert disk.parent.parent==run.HOME and not disk.is_symlink()
        with disk.open('rb') as f:
            offset=int.from_bytes(f.read(512)[454:458],"little")*512
        def copy(src,dest):
            subprocess.run([run.MCOPY,'-i',f'{disk}@@{offset}','-so',src,dest],
                           check=True,stdin=subprocess.DEVNULL)
        (folder/PND).write_bytes(ticket())
        copy(folder/PND,'::ML/FILM/')
        copy(BASE/'ML/SETTINGS','::ML/')
        data=folder/ALBUM
        data.mkdir(parents=True)
        for name in (JPG,RAW):
            shutil.copyfile(ORIG/name,data/name)
        copy(data.parent,"::")
        changed={}
        def mutate(name):
            # Guest is stopped with the source closed. Change exactly one
            # byte in its unique midpoint sector, no directory/FAT changes.
            # This is the generated virtual SD in our private tempdir only.
            assert disk.is_file() and disk.parent.resolve().parent==run.HOME.resolve()
            assert disk.name=='sd.img' and disk.parent.name.startswith('s4-body-')
            blob=bytearray((ORIG/name).read_bytes())
            sector=(len(blob)//2)&~511
            target=blob[sector:sector+512]
            with disk.open('r+b') as f,mmap.mmap(f.fileno(),0) as image:
                pos=image.find(target)
                assert pos>=offset and not pos%512 and image.find(target,pos+1)==-1
                image[pos+64] ^= 1
                image.flush()
            blob[sector+64]^=1
            changed[name]=hashlib.sha256(blob).hexdigest()
            print('changed one byte',name,sector+64,flush=True)
        def boot(reboot=False):
            with tempfile.TemporaryFile() as log,subprocess.Popen(
                    ARGS,cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=log) as p:
                def read(requests):
                    for k,(addr,n) in requests.items():
                        path=folder/(k+'.raw')
                        path.unlink(missing_ok=True)
                        run.send(p,f'pmemsave 0x{addr:x} {n} {path.name}')
                    run.frame(p,folder)
                    result={k:(folder/(k+'.raw')).read_bytes() for k in requests}
                    assert all(len(result[k])==n for k,(_,n) in requests.items())
                    return result
                def state():
                    b=read(req)
                    row={k:struct.unpack('<I',v)[0] for k,v in b.items() if len(v)==4}
                    for ix in (2,3):
                        a=b['allocators']
                        label=a[ix*84:ix*84+16].split(b'\0')[0].decode()
                        row[label]=list(struct.unpack_from('<2I',a,ix*84+76))
                    assert row['ml_started'] and not row['last_error']
                    return row
                def mark(label,cond=lambda s:True,timeout=15,delay=.15):
                    end=time.monotonic()+timeout
                    while True:
                        s=state()
                        if cond(s):break
                        if time.monotonic()>end:
                            run.save_png(run.frame(p,folder),out/(case+'-timeout.png'))
                            raise AssertionError((case,label,s))
                        time.sleep(delay)
                    print(label,'mode',s['mode'],'state',s['studio_lab_state'],'pct',s['studio_lab_progress'],
                          'cr',s['cr_progress'],'shoot',s['shoot_malloc'],'SRM',s['srm_malloc'],
                          'play',[s.get('studio_lab_play_'+k) for k in ('drops','resumes','refused','bytes')],flush=True)
                    report['states'].append({'label':label,**s})
                    update()
                    return s
                try:
                    run.start_camera(p,folder,log,False)
                    time.sleep(1.85)
                    if not reboot:
                        active=mark('before',lambda r:r['studio_lab_progress']>3 and r['studio_rt_spare_bytes'])
                        assert active['studio_lab_state']==2 and active['shoot_malloc'][1]
                        if case=='play':
                            run.send(p,'sendkey shift 1100')
                            time.sleep(.3)
                            half=mark('half',lambda r:r['lab_paused'])
                            assert half['studio_rt_spare_bytes'] and not half['studio_lab_play_drops']
                            active=mark('after-half',lambda r:not r['lab_paused'] and
                                        r['studio_lab_progress']>half['studio_lab_progress'])
                        if case=='cr2':
                            active=mark('raw-stage',lambda r:0<r['cr_progress']<80,240,.08)
                        for count in range(1,3 if case=='repeat' else 2):
                            run.press(p,'p',.45)
                            a=mark('play',lambda r:r['mode']==1 and
                                   (r['lab_paused'] or case=='cr2') and
                                   (baseline or not r['studio_rt_spare_bytes']))
                            time.sleep(1.2)
                            b=mark('holding')
                            for s in (a,b):
                                assert s['mode']==1 and s['lab_running'] and s['srm_malloc']==[0,0]
                                if baseline:
                                    assert s['studio_rt_spare_bytes']==active['studio_rt_spare_bytes']
                                    assert s['shoot_malloc']==active['shoot_malloc']
                                else:
                                    assert not s['studio_rt_spare_bytes'] and s['shoot_malloc']==[0,0]
                                    if case=='cr2':
                                        assert not s['studio_lab_play_drops']
                                    else:
                                        assert s['studio_lab_play_drops']==count
                                        assert s['studio_lab_play_bytes']==active['studio_rt_spare_bytes']
                            if case=='halt':break
                            if case in ('jpg','raw'):
                                run.send(p,'stop')
                                read({'sync':req['lab_paused']})
                                mutate(JPG if case=='jpg' else RAW)
                                run.send(p,'cont')
                            run.press(p,'p',.75)
                            if case in ('jpg','raw'):
                                s=mark('refused',lambda r:r['q_review'] and not r['lab_running'])
                                assert s['studio_lab_play_refused']==1 and not s['studio_lab_play_resumes']
                                assert s['lab_error']==51 and s['studio_lab_state']==5
                                break
                            if case!='cr2':
                                active=mark('returned',lambda r:not r['mode'] and not r['lab_paused'] and
                                            r['studio_rt_spare_bytes'] and r['studio_lab_progress']>1)
                                if not baseline:
                                    assert active['studio_lab_play_resumes']==count
                        if case=='cancel':
                            from s9_menu_test import QuickBody
                            def snap(label):
                                frame=run.frame(p,folder)
                                # Capture no private photo content on success.
                                return frame
                            body=QuickBody(lambda k,d:run.press(p,k,d),snap)
                            body.quick('home',0)
                            run.press(p,'spc',1.1)
                            snap('film')
                            run.press(p,'bracket_right',.5)
                            run.press(p,'x',.65)
                            snap('after')
                            run.press(p,'delete',1)
                            s=mark('cancelled',lambda r:r['lab_cancel'] and not r['lab_running'])
                            assert s['studio_lab_state']==8 and not s['studio_rt_spare_bytes']
                            time.sleep(1)
                    if reboot or case not in ('halt','cancel','jpg','raw'):
                        s=mark('end',lambda r:not r['lab_running'] and r['studio_lab_state']>=3,360,.45)
                        assert s['studio_lab_state']==3 and s['studio_lab_progress']==100
                        assert not s['q_review'] and not s['studio_rt_spare_bytes']
                        assert s['shoot_malloc']==s['srm_malloc']==[0,0]
                        assert s['lab_head']==s['lab_tail']==1
                    run.press(p,'f10',.25)
                    assert p.wait(timeout=15)==0
                finally:
                    if p.poll() is None:p.kill()
        def extract(label):
            folder_out=folder/label
            folder_out.mkdir()
            copy('::DCIM',folder_out)
            copy('::ML/FILM',folder_out)
            return folder_out,folder_out/'FILM'
        boot()
        if case=='halt':
            before, film=extract('before-restart')
            assert (film/PND).read_bytes()==ticket() and not list(film.glob('*.JOK'))
            assert all(digest(before/ALBUM/n)==digest(ORIG/n) for n in (JPG,RAW))
            old={p.name:digest(p) for p in (film/'OUT').glob('*.TMP')}
            report['checks']['halt_originals_and_pnd']=True
            print('halt before publication, retained PND and private candidates',old,flush=True)
            boot(True)
        after,film=extract('result')
        success=case not in ('cancel','jpg','raw')
        assert not list(film.glob('*.JOK'))
        assert not list((film/'OUT').glob('*.CTX'))
        if case=='halt':
            assert {p.name:digest(p) for p in (film/'OUT').glob('*.TMP')}==old
        else:
            assert not list((film/'OUT').glob('*.TMP'))
        assert not list((film/'OUT').rglob('*.R??'))
        if case in ('jpg','raw'):
            assert (film/PND).read_bytes()==ticket()
        else:
            assert not list(film.glob('*.PND'))
        for n in (JPG,RAW):
            backup=film/'BACKUP/100CANON'/n
            output=digest(after/ALBUM/n)
            if success:
                assert digest(backup)==digest(ORIG/n)
                assert output==digest(BASE/ALBUM/n)
            else:
                assert not backup.exists() and output==changed.get(n,digest(ORIG/n))
            report['checks'][n]={'source':digest(ORIG/n),'dcim':output,'backup':digest(backup) if backup.exists() else None}
        logs=[line for f in film.glob('*.LOG') for line in f.read_text().splitlines() if JPG in line]
        report['checks']['logs']=logs
        if success:
            assert len(logs)==1 and all(x in logs[0] for x in (' E00 ',' raw=1 ',' outcome=1 ',' job=0x28fb '))
            assert (' reopen='+('0' if baseline or case in ('halt','cr2') else '2' if case=='repeat' else '1')+' ') in logs[0]
        report['pass']=True
        update()
        print('PASS',case,flush=True)


if __name__=='__main__':
    for action in sys.argv[1:] or ('baseline','play','repeat','halt','cancel','jpg','raw','cr2'):
        simulate(action)
