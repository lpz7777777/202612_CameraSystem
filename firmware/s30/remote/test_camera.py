"""Disposable 700D ARM fixture. USB data phase replaced by a local callback.
Run from WSL. The release never contains this fixture or its dummy files.
"""
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[3]
base=root/'firmware/link/ptp'
p=base/'loop.py'
src=p.read_text()
def swap(a,b):
    global src
    assert src.count(a)==1,a
    src=src.replace(a,b)
src=src.replace('s29b','s30a').replace('link-tests/ptp','s30a-tests/transport').replace('700D.115-S29.2','700D.115-S30.1')
src=src[:src.index('    for rel in')]+src[src.index("    p=tree/'src/menu.c'"):]
head=(base/'camera_test.h').read_text().split('    uint32_t size=0;')[0]
head=head.replace('    if (t_mode==3)','''    if (t_mode==6)
    {
        if (!t_source || t_len!=(unsigned)n || FIO_WriteFile(t_source,p,n)!=n) return 4;
        return 0;
    }
    if (t_mode==3)''')
head+=r'''
    Sha256_Init(&t_hash);
    Sha256_Final(&t_hash,t_sha);
    TC(t_call(1,0,0,0,PTP_RC_OK));
    t_step=1;
    while (sl_access!=2) msleep(100);
    TC(t_call(7,1,0,0,SL_DENIED));
    TC(t_call(6,0,0,50,SL_DENIED));
    t_step=2;
    while (rs_lab!=1 || gui_menu_shown()) msleep(100);
    msleep(1500);
    TC(t_call(7,9,0,0,SL_DENIED));
    TC(t_call(7,1,1,0,SL_INVALID));
    TC(t_call(6,0,345599,2,SL_INVALID));
    TC(t_call(6,1,0,1000,SL_INVALID));
    t_source=FIO_CreateFile("B:/PANELS.BIN");
    TC(t_source);
    TC(t_call(6,1,0,1024,PTP_RC_OK));
    const unsigned ops[]={1,2,4,6,3};
    for (unsigned i=0;i<COUNT(ops);i++)
    {
        TC(t_call(7,ops[i],i,0,PTP_RC_OK));
        unsigned start=get_ms_clock();
        while (rs_result==1 && (unsigned)(get_ms_clock()-start)<6000) msleep(30);
        TC(t_call(1,0,0,0,PTP_RC_OK));
        TC(rs_result==2);
        TC(t_call(7,ops[i],i,0,SL_INVALID));
        TC(studio_lab_frame==i+2);
        for (t_pos=0;t_pos<345600;)
        {
            int n=MIN(345600-t_pos,SL_PACKET);
            TC(t_call(6,i+2,t_pos,n,PTP_RC_OK));
            t_pos+=n;
            t_chunks++;
        }
    }
    t_step=5;
out:
    if (t_source) FIO_CloseFile(t_source);
}
TASK_CREATE("USB_fixture",test_bridge,0,0x1d,0x3000);
#undef TC
'''
swap("    shutil.copyfile(here/'camera_test.h',tree/'src/camera_test.h')",
     "    (tree/'src/camera_test.h').write_text("+repr(head)+")")
src=src[:src.index("                    key('spc',1.1)")] + '''
                    key('spc',.65);key('spc',.85)
                    wait('grant',lambda v:v['t_step']==2)
                    for _ in range(3):key('down')
                    key('spc',.75)
                    key('delete',1.25)
                    v=wait('frames',lambda v:v['t_step']==5)
                    assert v['t_chunks']==110
                    key('f10',.4)
                    assert proc.wait(timeout=15)==0
                finally:
                    if proc.poll() is None:proc.kill()
            sd=folder/'sd.img'
            with sd.open('rb') as f:offset=int.from_bytes(f.read(512)[454:458],"little")*512
            subprocess.run([run.MCOPY,'-i',f'{sd}@@{offset}','-os','::PANELS.BIN',tmp],check=True)
            blob=(tmp/'PANELS.BIN').read_bytes()
            assert len(blob)==1024+345600*5
            import remote
            palette=remote.camera_palette(blob[:1024])
            hashes=set()
            for i,label in enumerate(['dash','quick','right','down','back']):
                pixels=blob[1024+i*345600:1024+(i+1)*345600]
                assert len(set(pixels))>=4
                hashes.add(sha(pixels))
                (out/(label+'.png')).write_bytes(remote.indexed_png(pixels,palette))
            assert len(hashes)>=4
            print('PASS virtual camera PTP, five distinct actions, 110 slices, no remote SET')
if __name__=='__main__':main()
'''
exec(compile(src,str(p),'exec'),{'__name__':'__main__','__file__':str(p)})
