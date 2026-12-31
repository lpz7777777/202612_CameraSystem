"""Synthetic reports only."""
import struct
import unittest
import sample35

class EmptyGrid(unittest.TestCase):
    def test_reject_late_reference(self):
        packet=bytearray(1920)
        identity=dict(seq=2,serial=1,file=3221)
        struct.pack_into('<16I',packet,0,0x35355053,2,1,3221,*([0]*11),1)
        self.assertEqual(sample35.unpack(packet,identity,True)['refmask'],[0,0])
        struct.pack_into('<I',packet,48,1)
        packet[1152]=1
        with self.assertRaisesRegex(RuntimeError,'参考点'):
            sample35.unpack(packet,identity,True)
