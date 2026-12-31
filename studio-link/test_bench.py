"""Offline end-to-end host sampling. No devices or SDK."""
import contextlib
import json
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from PIL import Image

import bench
import remote
import review
import link_client as link


class Sample(unittest.TestCase):
    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.home=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.s=dict(token=123456, build='S31', lab=3, lab_seq=7, lab_result=0,
                    write=1, persistent=1, small=20000, paused=0, received=0,
                    screen=0, locked=95, gui=0, dialog=0, menu=0, playback=0,
                    busy=0, queued=0, io=0, state=0, battery=2, error=0,
                    film=8, file=3200, uptime_ms=50000)
        self.inbox=None
        self.calls=[]
        self.after=dict(file=3201, state=3, progress=100, uptime_ms=110000)
        jpeg=io.BytesIO()
        Image.new('RGB',(720,480)).save(jpeg,format='JPEG')
        self.data=jpeg.getvalue()
        self.row=dict(photo='IMG_3201.JPG',film=8,code='E00',state=3,pct=100,
                      total=56000,rawms=8000,wr=len(self.data))
        self.active=False
        @contextlib.contextmanager
        def connection(backend):
            self.assertFalse(self.active)
            self.active=True
            try:yield self
            finally:self.active=False
        for obj,key,value in [(link,'HOME',self.home),(review,'receipts',self.home/'receipts'),
                    (remote,'connection',connection),(review,'sdk',self.sdk)]:
            stack.enter_context(patch.object(obj,key,value))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(patch.object(remote,'enumerate_devices',side_effect=AssertionError('no USB')))

    def status(self):return self.s.copy()
    def info(self,key):
        self.assertEqual(key,1019)
        return self.inbox
    def call(self,*args):
        self.assertEqual(args,(7,getattr(self,'op',10),7,0))
        self.calls.append('grant')
        self.s.update(lab_seq=8,lab_result=2)
    def collect(self,kind):
        self.assertTrue(self.active)
        self.assertEqual(kind,'logs')
        return self.home,{},[self.row],8
    def sdk(self,args,approval=None):
        self.assertFalse(self.active)
        if args==['-SingleCapture']:
            self.assertTrue(approval)
            self.calls.append('shot')
            self.s.update(self.after)
            return SimpleNamespace(returncode=0,stdout=b'CANON_CAPTURE_DISPATCHED')
        self.assertEqual(args,['-ReadCamera','-Frame','3201','-Preview'])
        self.calls.append('read')
        return SimpleNamespace(returncode=0,stdout=self.data)

    def test_readonly(self):
        bench.run('wpd',False)
        self.assertEqual(self.calls,[])
        self.assertFalse(list(self.home.iterdir()))
    def test_no_capture_if_wrong_input_or_staged(self):
        for self.inbox,n,f in [(None,3201,8),(None,3200,2),(4096,3200,8)]:
            with self.assertRaises(RuntimeError):bench.run('wpd',True,n,f)
        self.assertEqual(self.calls,[])
    def test_single_sample(self):
        folder=bench.run('wpd',True,3200,8)
        self.assertEqual(self.calls,['grant','shot','read'])
        self.assertEqual(json.loads((folder/'jpeg.json').read_text())['dimensions'],[720,480])
        for f in self.home.rglob('*.json*'):self.assertNotIn('"token"',f.read_text())
    def test_disconnect_no_repeat(self):
        self.after['token']=12
        with self.assertRaises(RuntimeError):bench.run('wpd',True,3200,8)
        self.assertEqual(self.calls,['grant','shot'])
    def test_wrong_log_no_repeat(self):
        self.row['photo']='IMG_3199.JPG'
        with self.assertRaises(RuntimeError):bench.run('wpd',True,3200,8)
        self.assertEqual(self.calls,['grant','shot'])
    def test_wrong_jpeg_no_repeat(self):
        self.row['wr']+=1
        with self.assertRaises(RuntimeError):bench.run('wpd',True,3200,8)
        self.assertEqual(self.calls,['grant','shot','read'])

    def test_s32_same_protocol(self):
        self.s.update(build='S32')
        bench.run('wpd',True,3200,8)
        self.assertEqual(self.calls,['grant','shot','read'])
    def test_s31_cannot_instrument(self):
        with self.assertRaises(RuntimeError):bench.run('wpd',True,3200,8,True)
        self.assertFalse(self.calls)
    def test_probe_bounded(self):
        import digic, struct
        self.s.update(build='S32')
        self.op=11
        raw=bytearray(704)
        struct.pack_into('<16I',raw,0,0x3233504a,8,2000,1,2500,75,0,0,33,33,0,0,1,0,1234,13)
        struct.pack_into('<10I',raw,64,33,33,0xd03,0x05000005,0,0,0,0,0,0)
        real=self.call
        def call(*args):
            if args[0]==7:return real(*args)
            self.assertEqual(args,(6,digic.ITEM,0,704))
            return bytes(raw)
        self.call=call
        folder=bench.run('wpd',True,3200,8,True)
        self.assertEqual(self.calls,['grant','shot','read'])
        row=json.loads((folder/'digic.json').read_text())['rows'][0]
        self.assertEqual((row['read'],row['write'],row['samples']),(13,20,33))
        for corrupt in (raw[:-1],bytearray(704),raw[:-1]+b'x'):
            with self.assertRaises(RuntimeError):digic.unpack(corrupt,8)
        with self.assertRaises(RuntimeError):digic.unpack(raw,9)

    def test_s33_traces(self):
        import digic,struct
        self.s.update(build='S33')
        self.op=11
        mock=bytearray(1040)
        struct.pack_into('<20I',mock,0,0x3333504a,8,1000,1,5000,2300,0,0,0,0,0,0,1,0,830,11,2,2,1,1)
        struct.pack_into('<10I',mock,80,99|(100<<16),2,0x161c03,0x0500000a,0,0,0,0,0,0)
        h=bytearray(284)
        struct.pack_into('<8I',h,0,0x33334853,8,3200,1,21000,20400,385,3201)
        real=self.call
        def call(*args):
            if args[0]==7:return real(*args)
            return {(6,digic.ITEM,0,1040):bytes(mock),(6,digic.HEAP33,0,284):bytes(h)}[args]
        self.call=call
        folder=bench.run('wpd',True,3200,8,True)
        self.assertEqual(self.calls,['grant','shot','read'])
        row=json.loads((folder/'digic.json').read_text())['rows'][0]
        self.assertEqual((row['read'],row['write'],row['samples'],row['last_tick']),(28,22,2,100))
        hp=json.loads((folder/'heap.json').read_text())
        self.assertEqual(set(hp['phases']),{'handoff','log','idle'})
        for b in [h[:-1],bytearray(284),h[:120]+b'x'+h[121:]]:
            with self.assertRaises(RuntimeError):digic.heap(b,8,3200,3201)
        with self.assertRaises(RuntimeError):digic.heap(h,7,3200,3201)
        with self.assertRaises(RuntimeError):digic.heap(h,8,3201,3202)
        for index,value in [(80,108),(84,3),(90,20),(76,3),(68,1)]:
            bad=mock.copy()
            bad[index]=value
            with self.assertRaises(RuntimeError):digic.unpack(bad,8,'S33')

    def test_s34_sample(self):
        import digic,struct,sample34
        self.s.update(build='S34')
        self.op=11
        d=bytearray(3200)
        pack=struct.pack_into
        pack('<20I',d,0,0x3433504a,8,1000,1,5000,100,0,0,0,0,2,2,1,0,100,2,0,0,0,0)
        pack('<12I',d,80,0,0,0,0,0,16,0,0,1,0,100,24)
        pos=128+32*52
        pack('<13I',d,pos,17|(18<<16),2,0x121903,0x03070700,0,0,0,0,0,0,0x50000,0,0x20010)
        pack('<8I',d,3136,25,17,0x50000,0x7fffe,0xffffffff,0,0,0)
        pack('<8I',d,3168,18,17,0,0,0,0,0,0)
        h=bytearray(284)
        pack('<8I',h,0,0x33334853,8,3200,1,21000,20400,385,3201)
        n=bytearray(592)
        pack('<8I',n,0,0x34344853,8,3200,3201,69,1,1,7)
        pack('<20I',n,32,5100,0,3200,1,4104,3,144,1,48,1,48,1,48,1,4104,0,1,0,0,0)
        pack('<4I',n,192,6000,0,3200,0)
        real=self.call
        def call(*args):
            if args[0]==7:return real(*args)
            return {(6,digic.ITEM,0,3200):bytes(d),(6,digic.HEAP33,0,284):bytes(h),
                    (6,sample34.HEAP,0,592):bytes(n)}[args]
        self.call=call
        folder=bench.run('wpd',True,3200,8,True)
        self.assertEqual(self.calls,['grant','shot','read'])
        report=json.loads((folder/'digic.json').read_text())
        self.assertEqual(report['rows'][0]['edge_links'],[5])
        self.assertEqual(report['details']['25']['offsets']['off1b'],-2)
        self.assertEqual(report['details']['25']['offsets']['off2b'],-1)
        points=json.loads((folder/'native.json').read_text())['phases']
        self.assertFalse(points['handoff']['valid'])
        self.assertEqual(points['boot']['suite_bytes'],48)
        for offset in (0,12,41,48,80,124,128,pos+10,pos+13,pos+49,3136,3168):
            bad=d.copy()
            bad[offset]^=1
            with self.assertRaises(RuntimeError,msg=str(offset)):sample34.unpack(bad,8)
        for offset in (0,4,8,12,16,28,44,52,56,60,72,88,92,112,208):
            bad=n.copy()
            bad[offset]^=1
            with self.assertRaises(RuntimeError,msg=str(offset)):sample34.owners(bad,8,3200,3201)
        with self.assertRaises(RuntimeError):sample34.owners(n[:-1])
        with self.assertRaises(RuntimeError):sample34.unpack(d[:-1],8)

    def test_owner_intervals(self):
        import sample34
        boot=dict.fromkeys(sample34.FIELDS,0)
        boot.update(valid=True,file=9999,serial=0,small=30000)
        local=dict(boot,file=1,serial=1,suite_count=3,suite_bytes=120,chunk_count=3,chunk_bytes=168,
                   other_count=3,other_bytes=192,other_64_80=3,small=29520)
        report=dict(header=dict(seq=0),phases=dict(boot=boot,local=local))
        self.assertTrue(sample34.account(report)['compatible_with_cache'])
        report['header'].update(seq=1,before=9999,file=1,serial=1)
        self.assertIsNone(sample34.account(report))  # prior job slot may be stale
        report['phases'].update(handoff=boot,canon_done=local,idle=dict(local,small=29512))
        self.assertEqual(sample34.account(report)['canon_done_to_idle'],8)
        local['other_64_80']=2
        self.assertFalse(sample34.account(report)['compatible_with_cache'])
        local['valid']=False
        self.assertIsNone(sample34.account(report))
        local.update(valid=True,serial=2)
        self.assertIsNone(sample34.account(report))

    def test_s35_samples(self):
        import digic, sample35, struct
        raw=bytearray(3200)
        struct.pack_into('<20I',raw,0,0x3533504a,8,1000,1,5000,99,0,0,0,0,0,0,2,0,50,3,2,0,3,0)
        for i,state in [(12,2),(24,3)]:
            struct.pack_into('<13I',raw,128+i*52,1+(1<<16),1,0x151c00|state,*([0]*10))
        self.assertEqual(len(digic.unpack(raw,8,'S35')['rows']),2)
        raw[128+12*52+8]=3
        with self.assertRaises(RuntimeError):digic.unpack(raw,8,'S35')
        data=bytearray(1920)
        identity=dict(seq=8,serial=7,file=3221)
        struct.pack_into('<16I',data,0,0x35355053,8,7,3221,31,0,1,3,7,11,21,31,1,2,0,1)
        struct.pack_into('<II',data,64,0x00030007,0xffffffff)
        data[128]=77
        out=sample35.unpack(data,identity,True)
        self.assertEqual((out['yuv'][0],out['cache']['boot'],out['cache']['local']),(77,[7,3],None))
        with self.assertRaises(RuntimeError):sample35.unpack(data,identity,False)
        for offset in [0,4,8,12,16,24,38,56,60,92,160,1152+24,1919]:
            damaged=data.copy()
            damaged[offset]^=1
            with self.assertRaises(RuntimeError,msg=str(offset)):sample35.unpack(damaged,identity,True)
        with self.assertRaises(RuntimeError):sample35.unpack(data[:-1],identity,True)

    def _capture35(self,probe,corrupt=False,build='S35'):
        import digic,sample34,sample35,struct
        self.s.update(build=build)
        self.op=11 if probe else 10
        packets={}
        for key,n,header in [
            (digic.HEAP33,284,[0x33334853,8,3200,1,21000,20400,385,3201]),
            (sample34.HEAP,592,[0x34344853,8,3200,3201,0,1,1,7]),
            (sample35.ITEM,1920,[0x35355053,8,1,3202 if corrupt else 3201]+[0]*11+[1,7])]:
            a=bytearray(n)
            struct.pack_into('<%dI'%len(header),a,0,*header)
            packets[(6,key,0,n)]=bytes(a)
        if probe:
            a=bytearray(3200)
            struct.pack_into('<5I',a,0,0x3533504a,8,1000,1,5000)
            packets[(6,digic.ITEM,0,3200)]=bytes(a)
            if build in ('S36','S36.1'):
                import sample36
                a=bytearray(sample36.SIZE+64*(build=='S36.1'))
                struct.pack_into('<10I',a,0,0x36334a53,8,1,0,32,0,0,0,1,32)
                packets[(6,sample36.ITEM,0,len(a))]=bytes(a)
        old=self.call
        def call(*args):
            if args[0]==7:return old(*args)
            return packets.pop(args)
        self.call=call
        if corrupt:
            with self.assertRaises(RuntimeError):bench.run('wpd',True,3200,8,probe)
        else:
            p=bench.run('wpd',True,3200,8,probe)
            self.assertEqual(json.loads((p/'pixels.json').read_text())['cache']['boot'],[7,0])
            self.assertEqual((p/'digic.json').exists(),probe)
        self.assertFalse(packets)
        self.assertEqual(self.calls,['grant','shot','read'])

    def test_35_ordinary(self):self._capture35(False)
    def test_35_probe(self):self._capture35(True)
    def test_35_reject_stale_without_new_shot(self):self._capture35(True,True)

    def test_36_ordinary(self):self._capture35(False,build='S36')
    def test_36a_probe(self):self._capture35(True,build='S36.1')
    def test_36a_ordinary(self):self._capture35(False,build='S36.1')
    def test_36a_reject(self):self._capture35(True,True,'S36.1')
    def test_36_probe(self):self._capture35(True,build='S36')
    def test_36_stale(self):self._capture35(True,True,'S36')
    def test_35a_ordinary(self):self._capture35(False,build='S35.1')
    def test_35a_probe(self):self._capture35(True,build='S35.1')
    def test_35a_reject_stale_without_new_shot(self):self._capture35(True,True,'S35.1')
    def test_35a_headroom_and_mode(self):
        self.s.update(build='S35.1')
        self.assertTrue(remote.permitted(self.s))
        self.assertTrue(review.can_capture(dict(self.s,authorized=True)))
        for v in (dict(small=review.SHOT_RESERVE-1),dict(battery=1),dict(queued=1),
                  dict(persistent=0),dict(build='S35.2')):
            self.assertFalse(review.can_capture(dict(self.s,authorized=True,**v)))
        self.assertFalse(self.calls)
