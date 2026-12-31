# SPDX-License-Identifier: GPL-2.0-or-later
"""Desktop negative controls, using synthetic 4:2:2 and the local IJG helper."""
import unittest
from check import *


def pack(planes):
    y,u,v=swatches(planes)
    return np.stack([u-128,y[:,:,0::2],v-128,y[:,:,1::2]],axis=-1).astype(np.uint8)

class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng=np.random.default_rng(37)
        im=Image.fromarray(rng.integers(0,256,(216,324,3),dtype=np.uint8))
        buf=BytesIO()
        im.resize((5184,3456),Image.Resampling.BILINEAR).save(buf,'JPEG',quality=83,subsampling=1)
        cls.raw=buf.getvalue()
        jpeg,_=preview(cls.raw)
        cls.models=list(models(jpeg))
        cls.b=pack(cls.models[0][1])

    def test_pack(self):
        data=dict(file=1234,blocks=[dict(x=x,y=y,uyvy=b.tobytes().hex()) for (x,y),b in zip(COORDS,self.b)])
        self.assertTrue(np.array_equal(samples(data),self.b))
        data['blocks'][2]['uyvy']='00'*255
        with self.assertRaises(ValueError):samples(data)
        data['blocks'][2]['uyvy']='00'*256
        data['blocks'][0]['x']+=2
        with self.assertRaises(ValueError):samples(data)
        with self.assertRaises(ValueError):samples(dict(file=1234,blocks=[]))

    def test_preview(self):
        with self.assertRaises(ValueError):preview(self.raw[:-2])
        with self.assertRaises(ValueError):preview(b'II*\x00'+b'\x00'*8)

    def test_partial(self):
        ids=[0,3,6]
        data=dict(file=1234,blocks=[dict(x=COORDS[i][0],y=COORDS[i][1],uyvy=self.b[i].tobytes().hex()) for i in ids])
        row=partial(data,self.raw)
        self.assertEqual(row['verdict'],'inconclusive_partial')
        self.assertEqual(row['observed'],ids)
        self.assertEqual(row['reference_error']['Y']['exact'],3*128)
        with self.assertRaises(ValueError):samples(data)
        data['blocks'].append(data['blocks'][0])
        with self.assertRaises(ValueError):partial(data,self.raw)

    def test_match(self):
        row=compare(self.b,self.models)
        self.assertEqual(row['verdict'],'supported_on_samples')
        self.assertTrue(all(row['checks'].values()))
        self.assertEqual(row['reference_error']['Y']['exact'],1024)
        self.assertEqual(row['reference_error']['Cr']['exact'],512)
        self.assertEqual(row['reference_error']['Cb']['exact'],512)

    def test_uv_swapped(self):
        row=compare(self.b[:,:,:,[2,1,0,3]],self.models)
        self.assertEqual(row['verdict'],'inconclusive')
        self.assertEqual(row['best_even_candidate']['layout'],'VYUY_signed_full')

    def test_alt_model(self):
        key,planes=self.models[1]
        row=compare(pack(planes),self.models)
        self.assertEqual(row['verdict'],'inconclusive')
        self.assertEqual(row['best_even_candidate']['model'],key)

    def test_controls(self):
        for wrong in [self.b[::-1],self.b[:,::-1],np.roll(self.b,1,axis=0),
                      self.b^np.array([128,0,128,0],np.uint8),np.zeros_like(self.b)]:
            self.assertEqual(compare(wrong,self.models)['verdict'],'inconclusive')

    def test_held_out(self):
        bad=self.b.copy()
        bad[1::2]=0
        row=compare(bad,self.models)
        self.assertEqual(row['best_even_candidate']['even'],0)
        self.assertGreater(row['best_even_candidate']['odd'],10)
        self.assertEqual(row['verdict'],'inconclusive')

if __name__=='__main__':unittest.main()
