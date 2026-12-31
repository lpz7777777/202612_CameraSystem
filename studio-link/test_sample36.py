import unittest,struct
import sample36 as sample

class Edges(unittest.TestCase):
    def setUp(self):
        self.h=dict(seq=3,reason=1,clock=4,ticks=6,rd28=2,wr22=2,wr21=0,rd25=0,wr18=0)
        self.raw=bytearray(sample.SIZE)
        struct.pack_into('<16I',self.raw,0,0x36334a53,3,4,0,32,3,1,0,
                         1,0,2,3|128,4,0,5,32)
    def test_schedule(self):
        d=sample.unpack(self.raw,self.h)
        self.assertEqual(d['summary']['encode_cb'],2)
        self.assertEqual(d['sampled_ticks']['gated'],2)
    def test_torn(self):
        for pos in (0,4,8,12,16,28,32,36,40,48,60,64,1055):
            b=self.raw.copy()
            b[pos]^=1 if pos==36 else 128
            with self.assertRaises(RuntimeError,msg=str(pos)):sample.unpack(b,self.h)
    def test_overlap(self):
        for m in (127,33,65,128|256,1<<29,1<<20,1<<25):
            b=self.raw.copy()
            struct.pack_into('<I',b,44,m)
            with self.assertRaises(RuntimeError,msg=str(m)):sample.unpack(b,self.h)
    def test_truncated(self):
        b=bytearray(sample.SIZE)
        struct.pack_into('<8I',b,0,0x36334a53,3,128,5,0,0,0,0)
        for i in range(128):struct.pack_into('<II',b,32+8*i,i+1,i%2)
        d=sample.unpack(b,dict(self.h,ticks=5000))
        self.assertEqual(d['sampled_ticks']['R28'],64)
        self.assertEqual(d['summary']['drops'],5)
    def test_why(self):
        self.assertEqual(sample.why(dict(why=6)),'佳能拍摄任务')
        self.assertEqual(sample.why(dict(why=-1)),'未报告')

    def test_36a_retained_counts(self):
        b=self.raw+bytes(64)
        struct.pack_into('<6I',b,sample.SIZE,2,0,1,5802319,3,990)
        self.assertEqual(sample.unpack(b,self.h,'S36.1')['counters'],[(1,5802319),(3,990)])
        with self.assertRaises(RuntimeError):sample.unpack(b,self.h,'S36')
        for index,value in [(0,8),(1,1),(2,4),(3,0),(4,1),(5,1<<26),(6,5)]:
            d=b.copy()
            struct.pack_into('<I',d,sample.SIZE+index*4,value)
            with self.assertRaises(RuntimeError):sample.unpack(d,self.h,'S36.1')
