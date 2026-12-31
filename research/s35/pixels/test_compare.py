#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
import unittest
import numpy as np
from compare import analyze

def fixture(negative=False,gray=False,swap=False):
    rng=np.random.default_rng(700115)
    rgb=rng.integers(16,240,size=(128,3))
    if gray:rgb[:]=rgb[:,0:1]
    r,g,b=rgb.T
    y=(.299*r+.587*g+.114*b)
    u=(b-y)/1.772
    v=(r-y)/1.402
    def pack(words):
        return sum((np.rint(w).astype('int64')%256)<<(8*i) for i,w in enumerate(words))
    raw=pack((u,y,v,y+1))
    ly=16+y*219/255
    smaller=pack((ly,128+v*224/255,ly+1,128+u*224/255))
    if negative:
        raw=rng.permutation(raw)
        smaller=rng.permutation(smaller)
    if swap:raw=np.roll(raw,64)
    return dict(mask=[255]*3,refmask=[65535]*2,yuv=np.concatenate((raw,smaller)).tolist(),
                ref=[rgb.tolist(),rgb.tolist()])

class Test(unittest.TestCase):
    def test_colour(self):
        d=analyze(fixture())
        self.assertTrue(d['raw']['half_layout_supported'])
        self.assertTrue(d['reduced']['supported'])
        for row,layout,sign,ran in [('raw','UYVY','signed','full'),('reduced','YVYU','offset128','legal')]:
            r=d[row]
            self.assertEqual(r['candidate'],dict(order=layout,chroma_origin=sign,luma_range=ran,chroma_range=ran,matrix='601'))
            self.assertTrue(r['discrimination']['order']['distinguished'])
            self.assertLess(r['on_holdout']['mae'],1)
            self.assertEqual(r['held_out'],64)
    def test_swap(self):
        d=analyze(fixture(swap=True))
        self.assertFalse(d['raw']['half_layout_supported'])
        self.assertTrue(d['swapped_control']['supported'])
    def test_random(self):
        d=analyze(fixture(negative=True))
        self.assertFalse(d['raw']['supported'] or d['reduced']['supported'])
    def test_gray(self):
        d=analyze(fixture(gray=True))
        for k in ('raw','reduced'):
            self.assertTrue(d[k]['supported'])
            for q in ('order','matrix','chroma_range','chroma_origin'):
                self.assertFalse(d[k]['discrimination'][q]['distinguished'])
    def test_flat(self):
        f=fixture()
        f['ref']=[[[128,128,128]]*128]*2
        f['yuv']=[0x80008000]*256
        d=analyze(f)
        self.assertFalse(d['raw']['supported'] or d['reduced']['supported'])
    def test_mask(self):
        f=fixture()
        f['mask']=[0,255,1]
        f['refmask']=[0xfff,0]
        d=analyze(f)
        self.assertEqual(d['raw']['usable'],32)
        self.assertEqual(d['reduced']['status'],'insufficient')
        self.assertFalse(d['raw']['half_layout_supported'])
    def test_invalid(self):
        for key,x in [('mask',[256]*3),('yuv',[-1]*256),('ref',[]),('refmask',[1.5,1.6])]:
            t=fixture()
            t[key]=x
            with self.assertRaises(ValueError):analyze(t)
if __name__=='__main__':unittest.main()
