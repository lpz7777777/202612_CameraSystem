#!/usr/bin/env python3
"""Exercise a simulated Canon playback handoff mid-JPEG on disposable FAT.
The extra task never enters release code. No camera or physical card access."""
import os, tempfile, time
from pathlib import Path
import s15_auto as q
from s15_auto import require

def inject(tree, mode):
    lab=tree/'src/lab.inc'
    code=lab.read_text()
    gate='    qtest_stage = 3;'
    assert code.count(gate)==1
    action={'delete':'FIO_RemoveFile(dst);',
            'replace':'FIO_RenameFile(dst,"B:/DCIM/100CANON/HELD.JPG"); FIO_RenameFile("B:/DCIM/100CANON/NEXT.JPG",dst);',
            'keep':''}[mode]
    task="""
    qtest_stage=3;
    while(studio_lab_state<3 && studio_lab_progress<16) msleep(10);
    qtest_pause=1;
    for (int i=0;i<300 && !lab_paused;i++) msleep(10);
    if (!lab_paused || !qtest_checkpoint) {qtest_stage=55;return;}
    qtest_p0=studio_lab_progress;
    """+action+"""
    msleep(400);
    qtest_p1=studio_lab_progress;
    qtest_pause=0;
    lab_signal(LAB_WORK);
    """
    code=code.replace(gate,task)
    anchor='int closed=!j->manual && io.in;'
    assert code.count(anchor)==1
    code=code.replace('FIO_CloseFile(io.in);io.in=0; }',
                      'FIO_CloseFile(io.in);io.in=0;if(qtest_pause)qtest_checkpoint++; }')
    assert 'qtest_checkpoint++' in code
    lab.write_text('volatile int qtest_pause,qtest_checkpoint,qtest_p0,qtest_p1;\n'+code)
    rt=tree/'src/runtime.inc'
    # S21 returned false directly. S22 returns ST_PLAYBACK from rt_blocked.
    gate='    if (PLAY_MODE || CURRENT_GUI_MODE==GUIMODE_PLAY) return '
    code=rt.read_text()
    assert code.count(gate)==1
    rt.write_text(code.replace(gate,gate.replace('PLAY_MODE','qtest_pause || PLAY_MODE',1)))

def check(mode,version):
    screens=Path(tempfile.mkdtemp(prefix=version+'-'+mode+'-',dir=q.run.PROJECT/'private/emulation'))
    with tempfile.TemporaryDirectory(prefix=version+'-delete-',dir=q.WORK) as tmp:
        payload,fields=q.temporary_build(Path(tmp),False,None,lambda tree:inject(tree,mode))
        with q.virtual_body(payload) as folder:
            album=folder/'DCIM/100CANON'
            album.mkdir(parents=True)
            first=q.fixture(864)
            second=bytearray(first)
            second[481]^=1
            (album/'QTEST.JPG').write_bytes(first)
            if mode=='replace': (album/'NEXT.JPG').write_bytes(second)
            q.disk(folder,'mcopy','-so',album.parent,'::')
            with q.observe(folder,screens,fields) as (key,snap,read):
                q.QuickBody(key,snap).quick('menu',0)
                key('spc',.95);key('spc',1.65);key('delete',1.6)
                t=time.monotonic()
                while True:
                    state=read(q.STATE,q.PROGRESS,'qtest_checkpoint','qtest_p0','qtest_p1','qtest_stage','lab_error')
                    if state[q.STATE]>=3 or state['qtest_stage']>3 or time.monotonic()-t>90:break
                    time.sleep(.22)
                print(mode,state,flush=True)
                require(state['qtest_checkpoint'] and 0<state['qtest_p0']==state['qtest_p1']<100,'Pause did not close the input')
                require(state[q.STATE]==(3 if mode=='keep' else 8),'Unexpected terminal state')
            q.disk(folder,'mcopy','-s','::DCIM',screens)
            q.disk(folder,'mcopy','-s','::ML/FILM',folder)
            dst=screens/'DCIM/100CANON/IMG_0001.JPG'
            film=folder/'FILM'
            backup=film/'BACKUP/100CANON/IMG_0001.JPG'
            if mode=='keep':require(backup.read_bytes()==first and dst.read_bytes()!=first,'JPEG did not resume')
            else:
                require(not backup.exists(),'Unexpected backup')
                require(not dst.exists() if mode=='delete' else dst.read_bytes()==second,'Deleted photo resurrected or changed replacement')
            tickets=list(film.glob('*.PND'))
            require(not list(film.glob('*.JOK')), 'Receipt without publication')
            if version in ('s23','s24','s25','s26','s27','s28') and mode != 'keep':
                # V2 keeps the original ticket for review. A missing DCF
                # file can also mean an interrupted rename or failed read.
                import struct
                require(len(tickets)==1, 'Expected one pending review')
                data=tickets[0].read_bytes()
                require(len(data)==100, 'V2 record length')
                r=struct.unpack('<9I32s8I',data)
                def fnv(buf):
                    h=2166136261
                    for x in buf: h=((h^x)*16777619)&0xffffffff
                    return h
                require(r[:2]==(0x31514c53,2) and r[5]==len(first) and r[6]==fnv(first[:1024])
                        and r[9].rstrip(b'\0')==b'B:/DCIM/100CANON/IMG_0001.JPG'
                        and r[10:12]==(0,0) and r[-1]==fnv(data[:-4]),
                        'Review record no longer identifies original source')
            else: require(not tickets,'Stale job')
            print('PASS',mode,'playing paused the JPEG, closed its source and respected DCF changes',flush=True)

if __name__=='__main__':
    import sys
    libs=q.run.HOME/'local/usr/lib/x86_64-linux-gnu'
    version=os.environ.setdefault('STUDIO_S15_RELEASE','s21')
    require(version in q.run.studio_since('s21'), 'Requires S21 or later')
    os.environ.update(LD_LIBRARY_PATH=f'{libs}:{libs}/pulseaudio',QEMU_AUDIO_DRV='none',SDL_AUDIODRIVER='dummy')
    for case in sys.argv[1:] or ['delete','replace','keep']:check(case,version)
