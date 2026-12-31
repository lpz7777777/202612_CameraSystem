"""Offline only. Real link_client.Session and wire validation, no USB endpoint."""
import contextlib
import io
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

import remote
from transport._wire import validate


def decode(data):
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    pos, chunks = 8, {}
    while pos < len(data):
        n, tag = struct.unpack_from(">I4s", data, pos)
        value = data[pos+8:pos+8+n]
        assert zlib.crc32(tag+value) == struct.unpack_from(">I", data, pos+8+n)[0]
        chunks[tag] = value
        pos += n+12
    assert pos == len(data) and chunks[b"IEND"] == b""
    assert struct.unpack(">IIBBBBB", chunks[b"IHDR"]) == (720,480,8,3,0,0,0)
    rows = zlib.decompress(chunks[b"IDAT"])
    assert len(rows) == 721*480 and rows[::721] == bytes(480)
    return b"".join(rows[i+1:i+721] for i in range(0,len(rows),721)), chunks[b"PLTE"]


class Clock:
    now = 0
    def monotonic(self):
        return self.now
    def sleep(self, delay):
        self.now += delay


class Camera:
    def __init__(self):
        self.s = dict(magic="SLK1",build="S30.2",token=15986478,write=1,lab=1,lab_seq=0,
                      lab_result=0,lab_frame=0,menu=0,playback=0,file=3183,screen=1,locked=0,
                      io=0,received=0,persistent=0,queued=0)
        self.palette = b"".join(bytes((0,0,i,3)) for i in range(256))
        self.pixels = bytes(range(256))*1350
        self.sent, self.read = [], []
        self.result = 2
        self.pending = 0
        self.lost_response = self.freeze = self.skip = False
        self.short = self.denied = False
        self.changed = True

    def exchange(self,args,phase,data):
        validate(args,phase,data)
        cmd,item,off,n,token = args
        assert token == (0 if cmd==1 else self.s["token"])
        if cmd == 1:
            if self.pending:
                self.pending -= 1
                if not self.pending:
                    self.s["lab_result"] = self.result
            return 0x2001,[],json.dumps(self.s).encode()
        if cmd == 6:
            self.read.append((item,off,n))
            if item == 1:
                return (0x2019,[],b"") if self.denied else (0x2001,[],self.palette)
            assert item in (0, self.s['lab_frame'])
            return 0x2001,[],self.pixels[off:off+n-int(self.short)]
        assert cmd==7 and phase=="none" and off==self.s["lab_seq"]
        self.sent.append((item,off))
        if item == 9:
            assert self.s["lab"]==2
            self.s["lab"]=1
        if self.lost_response:
            raise RuntimeError("connection lost")
        if self.freeze:
            return 0x2001,[],b""
        self.s.update(lab_seq=off+1+int(self.skip),lab_result=1,
                      lab_frame=off+2 if item<=6 and not self.s["menu"] else 0)
        self.pending=3
        if self.changed and item >= 7:
            key={7:"menu",8:"playback",9:"file"}[item]
            self.s[key]+=1
        return 0x2001,[],b""


class RemoteTest(unittest.TestCase):
    def setUp(self):
        self.camera=Camera()
        self.session=remote.link.Session(self.camera)
        self.clock=Clock()
        for mock in (patch.object(remote,"time",self.clock),
                     patch.object(remote,"enumerate_devices",side_effect=AssertionError("never enumerate")),
                     patch.object(remote,"WpdDevice",side_effect=AssertionError("never open"))):
            mock.start()
            self.addCleanup(mock.stop)

    @contextlib.contextmanager
    def connect(self,backend):
        self.assertIn(backend,("wpd","wia"))
        yield self.session

    def run_action(self,name,confirmed=False):
        return remote.execute(self.session,name,confirmed)

    def test_supported_builds_and_release_selection(self):
        for version,folder in (("S30.1","700D.115-s30a"),("S30.2","700D.115-s30b")):
            with self.subTest(version=version),patch.dict(self.camera.s,build=version):
                if version=="S30.1":
                    self.camera.s.pop("io")
                r=self.run_action("quick")
                self.assertEqual(r.state["build"],version)
                self.assertEqual("io" in r.state,version=="S30.2")
                self.assertEqual(remote.link.device_release(r.state).name,folder)
                self.assertEqual(decode(r.png)[0],self.camera.pixels)

    def test_s30b_diagnostics_read_only(self):
        # After reboot a saved Upload grant permits status, not a new lab session.
        # received=0 is a RAM counter. Do not infer an empty package or clear it.
        self.camera.s.update(lab=0,persistent=1,received=0)
        with patch.object(remote,"connection",self.connect):
            for code in range(9):
                self.camera.s["io"]=code
                out=io.StringIO()
                with contextlib.redirect_stdout(out):
                    remote.main(["status"])
                state=json.loads(out.getvalue())["status"]
                self.assertEqual((state["build"],state["io"],state["received"]),("S30.2",code,0))
                self.assertTrue(state["authorized"])
                self.assertNotIn("token",state)
                with self.assertRaises(RuntimeError):
                    self.run_action("front")
        self.assertFalse(self.camera.sent or self.camera.read)

    def test_expired_frame_does_not_replay(self):
        prior=self.run_action("quick")
        self.camera.s["lab_frame"]=0
        with self.assertRaises(RuntimeError):
            self.run_action("frame")
        self.assertEqual(self.camera.sent,[(2,0)])
        self.assertEqual(len(self.camera.read),23)
        self.assertEqual(decode(prior.png)[0],self.camera.pixels)

    def test_pixels(self):
        result=self.run_action("front")
        pixels,pal=decode(result.png)
        self.assertEqual(pixels,self.camera.pixels)
        self.assertEqual(pal,b"".join(bytes((i,)*3) for i in range(256)))
        self.assertEqual(self.camera.sent,[])
        self.assertEqual(len(self.camera.read),23)
        self.assertEqual(self.camera.read[0],(0,0,16384))
        self.assertEqual(self.camera.read[-2:],[(0,344064,1536),(1,0,1024)])
        self.assertNotIn("token",result.state)
        self.assertTrue(result.state["authorized"])

    def test_palette(self):
        raw=bytes((0,0,255,0, 255,0,100,1, 127,128,187,3, 128,127,90,3))+self.camera.palette[16:]
        p=remote.camera_palette(raw)
        self.assertEqual(p[:6],bytes([0,0,0,50,50,50]))
        self.assertEqual(p[6:9],bytes([255,150,0]))
        self.assertEqual(p[9:12],bytes([0,125,255]))
        self.assertEqual(remote.camera_palette(bytes(1024)),remote.default_palette())
        for self.camera.denied,self.camera.palette in [(True,b""),(False,b"\xff"*17),(False,bytes(1024))]:
            with self.subTest(denied=self.camera.denied):
                r=self.run_action("front")
                self.assertEqual(r.palette,"近似配色")
                self.assertEqual(decode(r.png)[1],remote.default_palette())

    def test_short_frame(self):
        self.camera.short=True
        with self.assertRaises(RuntimeError):
            self.run_action("dash")
        self.assertEqual(self.camera.sent,[(1,0)])
        self.assertEqual(len(self.camera.read),1)

    def test_navigation(self):
        for i,k in enumerate(("dash","quick","left","right","up","down"),1):
            r=self.run_action(k)
            self.assertEqual(r.source,f"离屏帧 {i+1}")
            self.assertEqual(self.camera.sent[-1],(i,i-1))
            self.assertEqual(self.camera.read[-2][0],i+1)
        self.assertEqual(decode(self.run_action("frame").png)[0],self.camera.pixels)
        self.camera.s["menu"]=1
        self.assertEqual(self.run_action("left").source,"机身前屏")
        self.assertEqual(self.camera.read[-2][0],0)
        self.assertEqual(len(self.camera.sent),7)

    def test_closed(self):
        for key,v in [("token",0),("lab",0),("write",0),("build","S30"),("lab_seq",-1),
                      ("lab_seq",0x7ffffffe),("lab_result",1)]:
            with self.subTest(key=key),patch.dict(self.camera.s,{key:v}):
                with self.assertRaises(RuntimeError):
                    self.run_action("dash")
        with self.assertRaises(RuntimeError):
            self.run_action("frame")
        self.assertFalse(self.camera.sent)
        self.assertFalse(self.camera.read)

    def test_rejection_and_timeout(self):
        for key,v in [("result",3),("result",4),("skip",True),("lost_response",True),("freeze",True)]:
            self.camera=Camera()
            self.session=remote.link.Session(self.camera)
            setattr(self.camera,key,v)
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                self.run_action("quick")
            self.assertEqual(self.camera.sent,[(2,0)])
            self.assertFalse(self.camera.read)

    def test_one_shot(self):
        with self.assertRaises(RuntimeError):
            self.run_action("shot",True)
        self.camera.s["lab"]=2
        with self.assertRaises(RuntimeError):
            self.run_action("shot")
        self.assertFalse(self.camera.sent)
        r=self.run_action("shot",True)
        self.assertEqual(r.state["lab"],1)
        self.assertEqual(r.state["file"],3184)
        self.assertIn("观察到",r.message)
        with self.assertRaises(RuntimeError):
            self.run_action("shot",True)
        self.assertEqual(self.camera.sent,[(9,0)])
        self.camera.s["lab"]=2
        self.camera.lost_response=True
        with self.assertRaises(RuntimeError):
            self.run_action("shot",True)
        self.assertEqual(self.camera.sent,[(9,0),(9,1)])

    def test_real_key_event_does_not_prove_capture(self):
        self.camera.changed=False
        self.camera.s["lab"]=2
        for name in ("menu","play","shot"):
            r=self.run_action(name,name=="shot")
            self.assertIn("尚未观察到",r.message)
            self.assertFalse(r.png)
        self.assertEqual(self.camera.sent,[(7,0),(8,1),(9,2)])

    def test_cli(self):
        with patch.object(remote,"connection",self.connect),TemporaryDirectory() as tmp:
            out=io.StringIO()
            with contextlib.redirect_stdout(out):
                remote.main(["dash","quick","right","down","left","--backend","wia","--out",tmp])
            self.assertNotIn("15986478",out.getvalue())
            files=sorted(Path(tmp).glob("*.png"))
            self.assertEqual(len(files),5)
            records=[json.loads(line) for line in out.getvalue().splitlines()]
            self.assertEqual([r["status"]["lab_frame"] for r in records],list(range(2,7)))
            self.assertEqual([Path(r["path"]).resolve() for r in records],[p.resolve() for p in files])
            frames=[(frame,off,min(16384,345600-off))
                    for frame in range(2,7) for off in range(0,345600,16384)]
            self.assertEqual(len(frames),110)
            self.assertEqual([q for q in self.camera.read if q[0]!=1],frames)
            self.assertEqual(self.camera.read.count((1,0,1024)),5)
            for path in files:
                self.assertEqual(decode(path.read_bytes())[0],self.camera.pixels)
            with self.assertRaises(SystemExit):
                remote.main(["front","--out",str(files[0])])
            with contextlib.redirect_stderr(io.StringIO()):
                for args in [["shot"],["shot","shot","--confirm-shot"],["shot","--confirm"]]:
                    with self.assertRaises(SystemExit):
                        remote.main(args)
            self.assertEqual(self.camera.sent,[(1,0),(2,1),(4,2),(6,3),(3,4)])

    def test_worker(self):
        jobs=remote.queue.Queue()
        replies=remote.queue.Queue()
        jobs.put(("quick",False))
        jobs.put(None)
        with patch.object(remote,"connection",self.connect):
            remote.service("wpd",jobs,replies)
        self.assertFalse(replies.get_nowait().png)
        self.assertTrue(replies.get_nowait().png)
        self.assertIsNone(replies.get_nowait())
        self.assertTrue(replies.empty())

    @unittest.skipUnless(os.name=="nt","Windows Tk check")
    def test_tk_disconnected_and_shot_prompt(self):
        import tkinter as tk
        # Destroy cycles from the hidden Tk fixture on the UI thread before
        # any following test starts COM worker threads and triggers GC.
        import gc
        self.addCleanup(gc.collect)
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        app=remote.Remote(root,"wpd")
        self.assertFalse(app.connected)
        self.assertTrue(app.jobs.empty())
        def enabled(name):
            return str(app.buttons[name][0]["state"])=="normal"
        self.assertFalse(enabled("dash"))
        self.camera.s.update(locked=1,screen=0)
        app.replies.put(self.run_action("status"))
        app.receive()
        self.assertIn("S30.2",app.indicator.cget("text"))
        self.assertTrue(enabled("dash") and enabled("quick"))
        self.assertFalse(any(enabled(k) for k in ("front","menu","play","shot")))
        self.camera.s.update(locked=0,screen=1)
        self.camera.s["lab"]=2
        app.replies.put(self.run_action("dash"))
        app.receive()
        self.assertEqual((app.image.width(),app.image.height()),(720,480))
        self.assertTrue(all(enabled(k) for k in ("save","front","frame","shot")))
        with patch("tkinter.messagebox.askyesno",return_value=False) as prompt:
            app.request("shot")
            prompt.assert_called_once()
        self.assertTrue(app.jobs.empty())
        with patch("tkinter.messagebox.askyesno",return_value=True):
            app.request("shot")
            app.request("shot")
        self.assertEqual(app.jobs.get_nowait(),("shot",True))
        self.assertTrue(app.jobs.empty())


if __name__=="__main__":
    unittest.main()
