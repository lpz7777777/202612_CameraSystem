"""Offline S30.2 review. The JPEG, WPD session, and Canon reader are synthetic."""
from contextlib import contextmanager
import gc
from io import BytesIO
import os
import queue
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

import remote
from remote import review


def sample(orientation=1):
    """A 2:1 downsample in the overview; asymmetric lines expose swapped axes."""
    image = Image.new("RGB", (1440, 960), "#13304a")
    draw = ImageDraw.Draw(image)
    for x in range(0, image.width, 17):
        draw.line((x, 0, x, image.height-1), fill=(x % 256, 186, 49), width=3)
    for y in range(0, image.height, 29):
        draw.line((0, y, image.width-1, y), fill=(82, y % 256, 243), width=5)
    draw.polygon([(5, 0), (130, 31), (124, 109)], fill="red")
    exif = Image.Exif()
    exif[274] = orientation
    out = BytesIO()
    image.save(out, format="JPEG", quality=90, exif=exif)
    return out.getvalue()


class ReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jpeg = sample()
        with Image.open(BytesIO(cls.jpeg)) as image:
            cls.original = image.convert("RGB")

    def setUp(self):
        self.before = dict(build="S30.2", token=185, write=1, lab=1,
                           lab_seq=5, lab_frame=0, lab_result=0, busy=0, state=3,
                           queued=0, menu=0, playback=0, received=0, file=427,
                           uptime_ms=9100, screen=0, locked=1)
        self.after = dict(self.before, uptime_ms=9350)
        self.owner = None
        self.trace = []
        self.opens = 0
        self.reject_reopen = False
        self.patch(remote, "enumerate_devices", side_effect=AssertionError("device enumeration"))
        self.patch(remote, "WpdDevice", side_effect=AssertionError("real session"))
        self.patch(review.subprocess, "run", side_effect=AssertionError("external process"))
        self.patch(review, "sdk", side_effect=AssertionError("Canon SDK"))
        self.patch(review, "capture_once", side_effect=AssertionError("capture"))
        self.read = self.patch(review, "read_jpeg", side_effect=self.read_sample)
        self.patch(remote, "connection", new=self.connected)

    def patch(self, target, key, **kwargs):
        m = patch.object(target, key, **kwargs)
        self.addCleanup(m.stop)
        return m.start()

    @contextmanager
    def connected(self, backend):
        self.assertIsNone(self.owner)
        self.opens += 1
        owner = self.opens
        if self.reject_reopen and owner > 1:
            raise RuntimeError("reconnect failed")
        status = self.before if owner == 1 else self.after
        self.owner = owner
        self.trace.append(("open", backend, owner))

        def current():
            self.assertEqual(self.owner, owner)
            self.trace.append(("status", owner))
            return dict(status)

        def call(cmd, item, off, n):
            self.assertEqual(self.owner, owner)
            if cmd == 7:
                self.assertEqual((item, off, n), (1, status["lab_seq"], 0))
                self.trace.append(("dash", owner))
                status.update(lab_seq=off+1, lab_result=2, lab_frame=off+2)
                return b""
            self.assertEqual(cmd, 6)
            self.assertIn(item, (1, status["lab_frame"]))
            return bytes(n)

        try:
            yield SimpleNamespace(status=current, call=call)
        finally:
            self.trace.append(("close", owner))
            self.owner = None

    def read_sample(self, number):
        self.assertIsNone(self.owner)
        self.trace.append(("canon", number))
        return self.jpeg

    def run_service(self, *names, backend="wpd"):
        jobs, replies = queue.Queue(), queue.Queue()
        for name in names:
            jobs.put((name, False))
        jobs.put(None)
        remote.service(backend, jobs, replies)
        self.assertIsNone(self.owner)
        return [replies.get_nowait() for _ in range(replies.qsize())]

    def assert_png(self, png, expected):
        with Image.open(BytesIO(png), formats=["PNG"]) as im:
            self.assertEqual(im.size, (720, 480))
            self.assertEqual(im.convert("RGB").tobytes(), expected.tobytes())

    def test_full_resolution_with_exif(self):
        photo = review.Photo(self.jpeg)
        self.assertEqual((photo.width, photo.height, photo.scale), (1440, 960, .5))
        self.assertEqual(photo.full.tobytes(), self.original.tobytes())
        self.assert_png(photo.png(), self.original.resize((720, 480), Image.Resampling.LANCZOS))
        portrait = review.Photo(sample(6))
        self.assertEqual((portrait.width, portrait.height), (960, 1440))
        self.assertEqual(portrait.full.tobytes(), self.original.transpose(Image.Transpose.ROTATE_270).tobytes())
        self.assertEqual(portrait.view().getpixel((0, 0)), (11, 13, 16))
        portrait.zoom(360, 240, 20)
        self.assert_png(portrait.png(), portrait.full.crop((120, 480, 840, 960)))

    def test_reject_bad_jpeg(self):
        for data in (b"", self.jpeg[2:], self.jpeg[:-2], self.jpeg[:256]+b"\xff\xd9",
                     b"\xff\xd8" + bytes(1024) + b"\xff\xd9"):
            with self.subTest(length=len(data)), self.assertRaises((RuntimeError, OSError)):
                review.Photo(data)
        # Edit only the declared dimensions; no large image allocation.
        start = self.jpeg.index(b"\xff\xc0")+5
        for w, h in ((5185, 100), (5184, 3457)):
            b = self.jpeg[:start]+h.to_bytes(2, "big")+w.to_bytes(2, "big")+self.jpeg[start+4:]
            with self.subTest(size=(w,h)), self.assertRaises(RuntimeError):
                review.Photo(b)

    def test_cursor_zoom_and_bounded_pan(self):
        photo = review.Photo(self.jpeg)
        initial = photo.png()
        photo.zoom(426, 294, 1)
        self.assertAlmostEqual(photo.scale, .8)
        self.assertAlmostEqual(photo.cx+66/photo.scale, 852)
        self.assertAlmostEqual(photo.cy+54/photo.scale, 588)
        photo.zoom(426, 294, 20)
        self.assertEqual(photo.scale, 1)
        self.assert_png(photo.png(), self.original.crop((426, 294, 1146, 774)))
        photo.drag(313, 211)
        photo.drag(333, 251)
        self.assert_png(photo.png(), self.original.crop((406, 254, 1126, 734)))
        photo.drag(5000, 5000)
        self.assert_png(photo.png(), self.original.crop((0, 0, 720, 480)))
        photo.drag(-5000, -5000)
        self.assert_png(photo.png(), self.original.crop((720, 480, 1440, 960)))
        photo.zoom(51, 90, -20)
        self.assertEqual(photo.png(), initial)
        self.assertIsNone(photo.anchor)
        self.assertEqual(photo.full.tobytes(), self.original.tobytes())

    def test_gate_before_read(self):
        self.assertEqual(review.require_idle(self.before), 427)
        self.assertEqual(review.require_idle(dict(self.before, lab=2, state=0, file=9999)), 9999)
        for name, value in (("build","S30.1"), ("token",0), ("write",0), ("lab",0),
                            ("busy",1), ("state",1), ("state",2), ("state",8),
                            ("queued",1), ("menu",1), ("playback",1), ("received",124),
                            ("lab_result",1), ("file",0), ("file",10000), ("file",True),
                            ("file","427")):
            with self.subTest(field=name,value=value), self.assertRaises(RuntimeError):
                review.require_idle(dict(self.before, **{name:value}))
        self.before["busy"] = 1
        status, error = self.run_service("review")
        self.assertTrue(status.state["busy"])
        self.assertIsInstance(error, str)
        self.read.assert_not_called()
        self.assertEqual(self.opens, 1)

    def test_release_read_reconnect_and_continue(self):
        status, result, dash, end = self.run_service("review", "dash")
        self.assertEqual(self.trace, [
            ("open","wpd",1), ("status",1), ("status",1), ("close",1),
            ("canon",427), ("open","wpd",2), ("status",2), ("status",2),
            ("dash",2), ("status",2), ("close",2)])
        self.read.assert_called_once_with(427)
        self.assertIsNone(end)
        self.assertIsNone(status.photo)
        self.assertEqual(result.source, "100CANON / IMG_0427.JPG")
        self.assertEqual(result.state["uptime_ms"], self.after["uptime_ms"])
        self.assertTrue(result.state["authorized"])
        self.assertNotIn("token", result.state)
        self.assertEqual(result.photo.full.tobytes(), self.original.tobytes())
        self.assert_png(result.png, result.photo.fit)
        self.assertIsNone(dash.photo)
        self.assertTrue(dash.png)

    def test_stale_or_busy_after_read_discarded(self):
        for key, value in (("token",186), ("uptime_ms",9099), ("file",428), ("busy",1),
                           ("lab",0), ("state",2), ("queued",1), ("playback",1), ("received",1)):
            self.opens = 0
            self.read.reset_mock()
            with self.subTest(field=key), patch.dict(self.after, {key:value}):
                status, error = self.run_service("review", "dash")
                self.read.assert_called_once_with(427)
                self.assertEqual(self.opens, 2)
                self.assertIsNone(status.photo)
                self.assertIsInstance(error, str)
                self.assertFalse(any(x[0]=="dash" for x in self.trace))

    def test_reader_failure_does_not_retry(self):
        self.read.side_effect = RuntimeError("reader error")
        status, error = self.run_service("review", "review", backend="wia")
        self.assertIsNone(status.photo)
        self.assertEqual(error, "reader error")
        self.assertEqual(self.trace[-1], ("close",1))
        self.assertEqual(self.opens, 1)
        self.read.assert_called_once_with(427)

    def test_failed_reconnect_never_publishes_image(self):
        self.reject_reopen = True
        status, error = self.run_service("review", "dash")
        self.assertFalse(status.png)
        self.assertEqual(error, "reconnect failed")
        self.assertEqual(self.opens, 2)
        self.assertEqual(self.trace[-2:], [("close",1), ("canon",427)])
        self.read.assert_called_once_with(427)

    @unittest.skipUnless(os.name=="nt","Windows Tk check")
    def test_hidden_tk_zoom_drag_and_dashboard(self):
        import tkinter as tk
        self.addCleanup(gc.collect)
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        status, result, dash, _ = self.run_service("review","dash")
        app = remote.Remote(root, "wpd")

        def show(reply):
            app.replies.put(reply)
            app.receive()

        def event(action, x=360, y=240, delta=120):
            app.photo_event(SimpleNamespace(x=x, y=y, delta=delta), action)

        def available():
            return str(app.buttons["review"][0]["state"])=="normal"

        self.assertFalse(available())
        show(status)
        self.assertTrue(available())  # lock and a dark LCD still permit read-only review
        for key, value in (("busy",1), ("queued",1), ("state",2), ("menu",1),
                           ("lab",0), ("build","S30.1"), ("received",10)):
            with self.subTest(key=key), patch.dict(app.state,{key:value}):
                app.refresh()
                self.assertFalse(available())
        app.refresh()
        app.request("review")
        self.assertEqual(app.jobs.get_nowait(), ("review",False))
        self.assertFalse(available())
        show(result)
        self.assertIn("JPEG", app.format_label.cget("text"))
        self.assertEqual(app.caption.cget("text"), "适合窗口")
        self.assertEqual((app.image.width(), app.image.height()), (720,480))
        event("wheel")
        self.assertEqual(app.caption.cget("text"), "80%")
        event("double")
        self.assertEqual(app.caption.cget("text"), "100%")
        self.assert_png(app.png, self.original.crop((360,240,1080,720)))
        event("press", 200,150)
        event("drag", 180,120)
        self.assert_png(app.png, self.original.crop((380,270,1100,750)))
        self.assertEqual(app.image.get(7,11), self.original.getpixel((387,281)))
        event("double")
        self.assertEqual(app.png, result.png)
        self.assertTrue(app.jobs.empty())
        app.request("dash")
        self.assertEqual(app.jobs.get_nowait(), ("dash",False))
        show(dash)
        self.assertIsNone(app.photo)
        self.assertIn("BMP", app.format_label.cget("text"))
        event("wheel")
        event("drag")
        self.assertEqual(app.png, dash.png)
        self.read.assert_called_once_with(427)


if __name__=="__main__":
    unittest.main()
