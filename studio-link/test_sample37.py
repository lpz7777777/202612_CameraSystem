import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
import sample37 as m

class McuTest(unittest.TestCase):
    def setUp(self):
        self.id=dict(seq=3,serial=9,file=1321)
        self.data=bytearray(struct.pack('<8I',0x37334d53,3,9,1321,0xffffff,0,30000,30000)+bytes(32))
        for k in range(24):self.data.extend(bytes([k])*256)
    def test_grid(self):
        header,enc,dec=m.unpack(self.data,self.id)
        self.assertEqual(header['raw'],30000)
        self.assertEqual(len(enc['blocks']),16)
        self.assertEqual(len(dec['blocks']),8)
        self.assertEqual(enc['blocks'][8],dict(x=320,y=1832,uyvy='08'*256))
        self.assertEqual(dec['blocks'][7],dict(x=1792,y=1160,uyvy='17'*256))
    def test_stale(self):
        for k in self.id:
            with self.assertRaises(RuntimeError):m.unpack(self.data,dict(self.id,**{k:7}))
    def test_reserved_and_length(self):
        with self.assertRaises(RuntimeError):m.unpack(self.data[:-4],self.id)
        for i in [0,16,20,24,28,32,60]:
            b=self.data.copy()
            struct.pack_into('<I',b,i,0xffffffff)
            with self.assertRaises(RuntimeError):m.unpack(b,self.id)
    def test_incomplete(self):
        struct.pack_into('<II',self.data,16,0x7fffff,0x800000)
        with self.assertRaises(RuntimeError):m.unpack(self.data,self.id)
        self.data[-256:]=bytes(256)
        self.assertEqual(len(m.unpack(self.data,self.id)[2]['blocks']),7)
    def test_short_and_type(self):
        s=Mock()
        for b in [bytes(8200),bytes(8192),bytes(8191)]:
            s.call.return_value=b
            with self.assertRaises(RuntimeError):m.reference(s,m.ITEM+1,8192)
    def test_reference(self):
        s=Mock()
        s.call.side_effect=[b'\xff\xd8'+bytes(m.STEP-2),bytes(28)+b'\xff\xd9']
        self.assertEqual(len(m.reference(s,m.ITEM+1,m.STEP+30)),m.STEP+30)
        s.call.assert_called_with(6,m.ITEM+1,m.STEP,30)
    def test_no_implicit_pair(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=Mock()
            s.call.return_value=self.data
            m.read(s,self.id,Path(tmp))
            s.call.assert_called_once_with(6,m.ITEM,0,m.SIZE)
            self.assertEqual(len(list(Path(tmp).iterdir())),3)
            with self.assertRaises(FileExistsError):m.read(s,self.id,Path(tmp))

    def test_wire_original_limits(self):
        from transport._wire import validate,WpdError
        def packet(i,a,b):
            return validate([6,i,a,b,12],'read',b'')
        for item in (m.ITEM+1,m.ITEM+2):
            for off in (0,22*m.STEP,64*1024*1024-m.STEP):
                packet(item,off,m.STEP)
            for off,n in [(1,1),(0,m.STEP+1),(64*1024*1024,1),(0,0)]:
                with self.assertRaises(WpdError):packet(item,off,n)
        for item in (0,1,m.ITEM,m.ITEM+3):
            with self.assertRaises(WpdError):packet(item,22*m.STEP,m.STEP)
