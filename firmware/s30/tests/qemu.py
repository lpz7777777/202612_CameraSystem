"""Exercise the exact S30 build on disposable 700D cards using older fixtures."""
from pathlib import Path
import sys

root=Path(__file__).resolve().parents[3]
tests=root/'private/organization/s30-tests'
mode=sys.argv.pop(1)
remote=mode.startswith('remote-')
if remote:mode=mode[7:]
fixture={'usb':'link/ptp/boot.py','photo':'s29a/pause/play.py','loop':'link/ptp/loop.py'}[mode]
p=root/'firmware'/fixture
code=p.read_text().replace('s29b','s30').replace('link-tests/ptp','s30-tests/ptp')
def swap(a,b):
    global code
    if code.count(a)!=1:raise RuntimeError(a)
    code=code.replace(a,b)
if mode=='photo':
    swap("else 's29a'","else 's30'")
    swap("'s29a-tests/pause'","'s30-tests/pause'")
    swap("for name in ('01.BIN','JSTREAM.MO'):", "for name in ('01.BIN',):")
elif mode=='usb':
    swap("names=['sl_access'", "names=['sl_keep','sl_access'")
    swap("for n in (1,2):", "for n in (1,2,3):")
    swap("home_accent(snap(f'boot{n}',0))", """home_accent(snap(f'boot{n}',2 if n==2 else 0))
                    assert data[f'boot{n}']['sl_keep']==(2 if n==2 else 0)""")
    swap("snap('debug'+str(n),0)","snap('debug'+str(n),2 if n==2 else 0)")
    swap("snap('off'+str(n),0)","snap('session'+str(n),2 if n==2 else 0)")
    swap("snap('readagain',1)", """snap('readagain',1)
                        key('down');key('down')
                        snap('long-off',1)
                        key('bracket_right')
                        snap('long-wheel',1)
                        assert data['long-wheel']['sl_keep']==0
                        key('bracket_left',.9)
                        key('spc',1)
                        snap('long-read',1)
                        assert data['long-read']['sl_keep']==1
                        key('spc',1)
                        snap('long-upload',2)
                        assert data['long-upload']['sl_keep']==2
                    elif n==2:
                        key('spc',1)
                        snap('forget',0)
                        assert data['forget']['sl_keep']==0""")
    swap("snap(f'home{n}',2-n)", "time.sleep(1.7);snap(f'home{n}',2 if n==1 else 0)")
    swap('PASS two boots, dial does not authorize, SET changes grants, permission survives menu close only',
         'PASS three boots: OFF, remembered Upload, revoked OFF; physical SET only')
elif mode=='loop':
    # Fixture runs a copy of S29.2, then installs the actual S30 release on it.
    swap("    shutil.copytree(src,tree,symlinks=True)", """    old=Path((Path.home()/'ml700d-work/s29b.path').read_text().strip())
    shutil.copytree(old,tree,symlinks=True)""")
    swap("ids=(1000,1001,1018)","ids=(1000,1001,1003,1004,1018)")
    swap("    shutil.copytree(prod,card)", "    shutil.copytree(root/'build/700D.115-s29b',card)")
    swap("    (card/link_client.MAP[1018]).write_bytes(b'Virtual card before update\\n')","")
if remote:
    if mode not in ('loop','photo'):raise ValueError(mode)
    code=code.replace('s30','s30a')
    if mode=='loop':
        swap('s29b.path','s30.path')
        swap('700D.115-s29b','700D.115-s30')
        swap('ids=(1000,1001,1003,1004,1018)','ids=(1000,1001,1004,1018)')
        swap("    for rel in ['studio_link.inc','studio_link_io.inc','studio_update.inc']:",
             "    for rel in ['studio_link_io.inc','studio_update.inc']:")
        swap('700D.115-S29.2','700D.115-S30')
exec(compile(code,str(p),'exec'),{'__name__':'__main__','__file__':str(p)})
