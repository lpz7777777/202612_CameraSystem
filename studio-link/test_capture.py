"""Offline only. No hardware and no real SDK or shutter calls."""
import contextlib
import json
from pathlib import Path
import queue
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import remote
import review

class CanonCapture(unittest.TestCase):
    def setUp(self):
        td=TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.records=Path(td.name)/'capture'
        self.s=dict(authorized=True,token=15,build='S30.2',write=1,lab=2,
                    file=3198,screen=0,locked=95,menu=0,playback=0,dialog=0,gui=0,busy=0,
                    state=0,battery=2,error=0,io=0,received=0,queued=0,uptime_ms=40000)
        for p in (patch.object(review,'receipts',self.records),
                  patch.object(review,'sdk',return_value=SimpleNamespace(returncode=0,stdout=b'CANON_CAPTURE_DISPATCHED\r\n')),
                  patch.object(remote,'enumerate_devices',side_effect=AssertionError('no USB')),
                  patch.object(remote,'WpdDevice',side_effect=AssertionError('no USB'))):
            p.start()
            self.addCleanup(p.stop)

    def test_refuse(self):
        self.assertTrue(review.can_capture(self.s))
        for k,v in dict(build='S30',write=0,lab=1,file=0,screen=1,locked=0,menu=1,playback=1,dialog=1,gui=2,
                        busy=1,state=2,battery=1,error=1,io=4,received=100,queued=1,uptime_ms=0,token=0).items():
            with self.subTest(k=k), self.assertRaises(RuntimeError):
                review.capture_once(dict(self.s,**{k:v}),True)
        for flag in (False,None,'yes',1):
            with self.assertRaises(RuntimeError):
                review.capture_once(self.s,flag)
        review.sdk.assert_not_called()
        self.assertFalse(self.records.exists())

    def test_no_retry_on_unknown_result(self):
        review.sdk.side_effect=TimeoutError('ack')
        with self.assertRaises(TimeoutError):
            review.capture_once(self.s,True)
        self.assertFalse(review.can_capture(self.s))
        with self.assertRaises(RuntimeError):
            review.capture_once(self.s,True)
        self.assertEqual(review.sdk.call_count,1)
        receipt=next(self.records.glob('*.json'))
        self.assertNotIn('token',json.loads(receipt.read_text()))

    def test_dispatch_rechecks_and_is_exclusive(self):
        session=SimpleNamespace(status=lambda: self.s.copy())
        active=[]
        @contextlib.contextmanager
        def connection(backend):
            active.append(backend)
            try: yield session
            finally: active.pop()
        def fake(args,stdin):
            self.assertEqual(active,[])
            self.assertEqual(args,['-SingleCapture'])
            self.assertRegex(stdin,rb'^STUDIO_ONE_700D [0-9]{18}\n$')
            self.s.update(file=3199,uptime_ms=45678,busy=1)
            return SimpleNamespace(returncode=0,stdout=b'CANON_CAPTURE_DISPATCHED\r\n')
        review.sdk.side_effect=fake
        jobs,results=queue.Queue(),queue.Queue()
        jobs.put(('canon',True))
        jobs.put(None)
        with patch.object(remote,'connection',connection):
            remote.service('wpd',jobs,results)
        self.assertEqual(results.get_nowait().state['file'],3198)
        final=results.get_nowait()
        self.assertEqual(final.state['file'],3199)
        self.assertNotIn('token',final.state)
        self.assertIsNone(results.get_nowait())
        self.assertEqual(review.sdk.call_count,1)
        self.s.update(busy=0)
        self.assertFalse(review.can_capture(self.s))

    def test_s31_requires_new_device_confirmation_for_every_frame(self):
        self.s.update(build='S31',lab=3,lab_seq=7,lab_result=0,persistent=1,small=22304,paused=0)
        calls=[]
        class Session:
            def call(inner,*a):
                calls.append(a)
            def status(inner):
                return dict(self.s,lab_seq=8,lab_result=2)
        self.assertTrue(review.can_capture(dict(self.s,small=17408)))
        for field,value in [('small',16384),('small',17407),('persistent',0),('paused',1),('lab',1)]:
            self.assertFalse(review.can_capture(dict(self.s,**{field:value})))
        with self.assertRaises(RuntimeError):
            review.capture_once(self.s,True)
        permit=remote.handoff(Session(),self.s)
        self.assertEqual(calls,[(7,10,7,0)])
        review.capture_once(self.s,True,permit)
        with self.assertRaises(FileExistsError):
            review.capture_once(self.s,True,permit)
        with self.assertRaises(RuntimeError):
            review.capture_once(dict(self.s,file=999),True,permit)
        with self.assertRaises(RuntimeError):
            review.capture_once(self.s,True,(*permit[:3],permit[3]-4))
        self.assertEqual(review.sdk.call_count,1)
        self.assertNotIn('token',next(self.records.glob('grant-*.json')).read_text())

    def test_s31_rejects_replay_and_mixed_state(self):
        self.s.update(build='S31',lab=2,lab_seq=9,lab_result=0,persistent=1,small=22304,paused=0)
        class Session:
            def call(inner,*a): self.assertEqual(a,(7,10,9,0))
            def status(inner): return dict(self.s,lab_seq=10,lab=1,lab_result=2,**inner.delta)
        for override in [dict(lab_seq=11),dict(lab_result=3),dict(lab=2),dict(screen=1),dict(busy=1),dict(token=1),
                         dict(small=16384),dict(film=8),dict(paused=1),dict(io=1),dict(queued=1),dict(received=8),dict(write=0)]:
            with patch.object(remote,'dispatch',return_value={**self.s,'lab_seq':10,'lab':1,'lab_result':2,**override}):
                if 'lab_seq' not in override and 'lab_result' not in override:
                    with self.assertRaises(RuntimeError):
                        remote.handoff(Session(),self.s)
        for action in [dict(lab_result=3),dict(lab_seq=11)]:
            with self.assertRaises(RuntimeError):
                mock=SimpleNamespace(status=lambda:{**self.s,'lab_seq':10,'lab':1,'lab_result':2,**action},call=lambda *a:None)
                remote.handoff(mock,self.s)
        session=Session()
        session.delta={}
        self.assertEqual(remote.handoff(session,self.s)[:3],(15,10,3198))
        review.sdk.assert_not_called()

    def test_no_silent_handoff_to_sdk(self):
        class Session:
            def status(inner):return self.s
            def call(inner,*a):raise AssertionError("no ML shot while locked")
        with self.assertRaises(RuntimeError):
            remote.execute(Session(),'shot',True)
        review.sdk.assert_not_called()

if __name__=='__main__':
    unittest.main()
