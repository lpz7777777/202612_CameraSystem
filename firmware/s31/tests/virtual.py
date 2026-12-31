#!/usr/bin/env python3
"""S31 integration tests on private 700D QEMU images only.

Uses the original PTP and playback fixtures in memory. The boot and upgrade
tests use unmodified release ELFs. The loop and panel tests build dedicated
throwaway ARM callbacks, so their package digests are NOT deployment codes.
"""
import argparse
import sys
from body import ROOT, Release, check, grants, package, upgrade
from pathlib import Path


def replace(text, old, new):
    check(text.count(old)==1, f"Fixture changed: {old!r}")
    return text.replace(old,new)


def adapter(kind, release):
    if kind=="photo":
        p=ROOT/"firmware/s29a/pause/play.py"
        text=replace(p.read_text(),"else 's29a'","else 's31'")
        text=replace(text,"'s29a-tests/pause'","'s31-tests/pause'")
        # Replaying S28 ticket bytes and comparing the whole original output
        # intentionally tests backward compatibility with the old engine hash.
        text=replace(text,"for name in ('01.BIN','JSTREAM.MO'):", "for name in ('01.BIN',):")
        text=replace(text,"('baseline','play','halt'","('baseline','play','shelf','halt'")
        text=replace(text,"    req={name:syms[name] for name in names}", """    names.extend(('slv_art_lease','slv_canvas','dash_canvas','menu_shown'))
    req={name:syms[name] for name in names}""")
        text=replace(text,"                        for count in range(1,3 if case=='repeat' else 2):",
                     """                        if case=='shelf':
                            from s9_menu_test import QuickBody
                            from s8_detect import GOLD
                            from studio_check import rgb
                            from s4_check import selected_row
                            from s5_check import center
                            sample=mark('before-shelf',lambda s:0<s['cr_progress']<70 and
                                        (s['slv_art_lease']==2 or s['cr_progress']>=6),240,.04)
                            body=QuickBody(lambda k,d:run.press(p,k,d),lambda label:run.frame(p,folder))
                            body.quick('during-raw',0)
                            run.press(p,'spc',1.2)
                            front=mark('shelf-open',lambda s:s['menu_shown'] and s['slv_art_lease']!=2)
                            assert front['slv_canvas'] and front['dash_canvas']
                            def gallery(label):
                                pic=run.frame(p,folder)
                                run.save_png(pic,out/(label+'.png'))
                                assert rgb(pic,65,89)==GOLD
                                indices=[x for x in range(11) if rgb(pic,265+19*x,307)==GOLD]
                                assert len(indices)==1,(label,indices)
                                return indices[0],center(pic)
                            initial=gallery('shelf-first')
                            run.press(p,'q',.95)
                            assert selected_row(run.frame(p,folder),GOLD)==initial[0]
                            run.press(p,'q',1.0)
                            assert gallery('shelf-return')==initial
                            report['checks']['shelf']=dict(stock=initial[0],loan_seen=sample['slv_art_lease']==2,
                                menu_lease=front['slv_art_lease'],open_pct=front['cr_progress'])
                            run.press(p,'delete',1.2)
                            mark('shelf-closed',lambda s:not s['menu_shown'])
                        for count in range(1,3 if case=='repeat' else 2):
                            if case=='shelf':break""")
        text=replace(text,"('halt','cr2')","('halt','cr2','shelf')")
        text=replace(text,"                        assert not s['q_review'] and not s['studio_rt_spare_bytes']",
                     """                        assert not s['q_review'] and not s['studio_rt_spare_bytes']
                        assert s['slv_art_lease']!=2""")
    elif kind=="panel":
        p=ROOT/"firmware/s30/remote/test_camera.py"
        text=p.read_text().replace("s30a","s31").replace("S30.1","S31")
        text=replace(text,"    TC(t_call(7,9,0,0,SL_DENIED));",
                     "    TC(t_call(7,9,0,0,SL_DENIED));\n    TC(t_call(7,10,0,0,SL_DENIED));")
        text=replace(text,"                    assert v['t_chunks']==110","""                    assert v['t_chunks']==110
                    status=json.loads(v['t_json'])
                    assert status['build']=='S31' and status['lab']==1
                    assert status['lab_seq']==5 and status['lab_result']==2
                    assert status['lab_frame']==6 and not status['busy']
                    assert all(type(status[k]) is int for k in ('small','wait','stage','tries'))
                    assert len(v['t_json'])<768 and status['received']==0""")
    elif kind=="handoff":
        p=ROOT/"firmware/link/ptp/loop.py"
        text=p.read_text().replace("s29b","s31").replace("link-tests/ptp","s31-tests/handoff")
        text=replace(text,"700D.115-S29.2","700D.115-S31")
        text=text[:text.index("    for rel in")]+text[text.index("    p=tree/'src/menu.c'"):]
        head=(p.parent/"camera_test.h").read_text().split("    uint32_t size=0;")[0]
        head+=Path(__file__).with_name("handoff.inc").read_text()
        text=replace(text,"    shutil.copyfile(here/'camera_test.h',tree/'src/camera_test.h')",
                     "    (tree/'src/camera_test.h').write_text("+repr(head)+")")
        text=text[:text.index("                    for _ in range(3):key('down')")]+"""
                    for _ in range(5):key('down')
                    key('spc',1);key('spc',1)
                    wait('upload',lambda v:v['t_step']==2)
                    key('down');key('spc',1)
                    def status(label,step,lab,seq,res):
                        v=wait(label,lambda v:v['t_step']==step)
                        s=json.loads(v['t_json'])
                        assert s['build']=='S31' and s['persistent']==1 and s['write']==1
                        assert (s['lab'],s['lab_seq'],s['lab_result'])==(lab,seq,res)
                        assert not s['queued'] and not s['error'] and not s['state']
                        return s
                    first=status('panel',3,1,0,0)
                    key('spc',1)
                    once=status('once-refused',4,1,1,3)
                    key('down');key('spc',1)
                    keep=status('persistent-refused',5,3,2,3)
                    key('delete',2)
                    home=status('unlocked-refused',6,3,3,3)
                    assert home['screen']==1 and not home['locked'] and not home['menu']
                    assert first['file']==once['file']==keep['file']==home['file']
                    key('f10',.4)
                    assert proc.wait(timeout=15)==0
                finally:
                    if proc.poll() is None:proc.kill()
            from body import media
            assert not media(folder)
            result['verified']={'queued':0,'photo':False,'worker_refusals':3,'persistent':True}
            (out/'stages.json').write_text(json.dumps(result,indent=2))
            print('PASS no Canon link, no shutter, no grant, no replay, one-shot consumed, Test+ kept')
if __name__=='__main__':main()
"""
    elif kind=="loop":
        old=Release("s30b")
        ids,_=package(old,release)
        p=ROOT/"firmware/link/ptp/loop.py"
        text=p.read_text().replace("s29b","s31").replace("link-tests/ptp","s31-tests/ptp")
        text=replace(text,"ids=(1000,1001,1018)","ids="+repr(tuple(sorted(ids))))
        text=replace(text,"700D.115-S29.2","700D.115-S30.2")
        # Only the older side needs the simulated USB callbacks.
        begin=text.index("    shutil.copytree(src,tree,symlinks=True)")
        end=text.index("    p=tree/'src/menu.c'",begin)
        text=text[:begin]+"""    old=Path((Path.home()/'ml700d-work/s30b.path').read_text().strip())
    shutil.copytree(old,tree,symlinks=True)
"""+text[end:]
        text=replace(text,"    shutil.copytree(prod,card)","    shutil.copytree(root/'build/700D.115-s30b',card)")
        text=replace(text,"    (card/link_client.MAP[1018]).write_bytes(b'Virtual card before update\\n')","")
        text=replace(text,"'sl_registration','sl_state'","'sl_registration','sl_state','rs_lab','rs_keep'")
        text=replace(text,"assert len(released)==5","assert len(released)==7")
    else:
        raise ValueError(kind)
    return compile(text,str(p),"exec"),str(p)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=("boot","upgrade","loop","panel","photo","handoff"))
    cli.add_argument("case",nargs="*")
    args=cli.parse_args()
    if sys.flags.optimize or not sys.platform.startswith("linux"):
        cli.error("Use a WSL Python interpreter with assertions enabled")
    if args.mode=="photo":
        if not args.case or not set(args.case)<={"play","cr2","shelf","halt","cancel","jpg","raw","repeat"}:
            cli.error("Select play, cr2, shelf, halt, cancel, jpg, raw, repeat")
    elif args.case:
        cli.error("Extra arguments are only accepted for photo")
    release=Release("s31")
    if args.mode=="boot":
        grants(release)
    elif args.mode=="upgrade":
        upgrade(release)
    else:
        code,path=adapter(args.mode,release)
        sys.argv=[path]+args.case
        exec(code,{"__name__":"__main__","__file__":path})
        release.check()


if __name__=="__main__":
    main()
