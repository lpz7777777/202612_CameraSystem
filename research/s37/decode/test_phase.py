# SPDX-License-Identifier: GPL-2.0-or-later
"""No photographs. Independent checks for the frozen 3/8 hypothesis."""
import unittest
from phase import *


class Origin(unittest.TestCase):
    def test_coordinates(self):
        # A 3-code increment at each input location means each output location
        # advances 8 codes on sections with no wrap. Exercise both axes.
        for axis in ('x','y'):
            planes=[]
            for d in (1,2,2):
                shape=(3456,5184//d)
                domain=np.arange(shape[1] if axis=='x' else shape[0])
                ramp=(3*domain%256).astype(np.uint8)
                planes.append(np.broadcast_to(ramp[None,:] if axis=='x' else ramp[:,None],shape))
            for values,d in zip(crop(planes),(1,2,2)):
                for k,(x0,y0) in enumerate(COORDS):
                    for j,row in enumerate(values[k]):
                        for i,value in enumerate(row):
                            index=(x0//d+i) if axis=='x' else (y0+j)
                            n,q=divmod(index*8,3)
                            a,b=3*n%256,3*(n+1)%256
                            self.assertEqual(value,round(a+(b-a)*q/3))

    def test_independent_oracle(self):
        rng=np.random.default_rng(3701)
        planes=[rng.integers(0,256,(3456,5184//d),dtype=np.uint8) for d in (1,2,2)]
        y,u,v=crop(planes)
        b=np.stack([u-128,y[:,:,0::2],v-128,y[:,:,1::2]],axis=-1).astype(np.uint8)
        for values,d,source in zip((y,u,v),(1,2,2),planes):
            for k,(x0,y0) in enumerate(COORDS):
                for j,row in enumerate(values[k]):
                    for i,value in enumerate(row):
                        x,y=(x0//d+i)*8/3,(y0+j)*8/3
                        t,s=int(y),int(x)
                        m=source[t:t+2,s:s+2].astype(float)
                        a,c=[round(l+(r-l)*(x-s)) for l,r in m]
                        self.assertEqual(value,round(a+(c-a)*(y-t)))
        row=evaluate(b,planes,{})
        self.assertEqual(row['exact'],2048)
        self.assertTrue(all(row['checks'].values()))
        for wrong in (b[:,::-1],b[::-1],b[:,:,:,[2,1,0,3]]):
            self.assertEqual(evaluate(wrong,planes,{})['verdict'],'inconclusive')

    def test_constant(self):
        planes=tuple(np.broadcast_to(np.uint8(128),(3456,5184//d)) for d in (1,2,2))
        b=np.zeros((8,8,8,4),np.uint8)
        b[:,:,:,1::2]=128
        row=evaluate(b,planes,{})
        self.assertEqual(row['exact'],2048)
        self.assertEqual(row['verdict'],'inconclusive')

if __name__=='__main__':unittest.main()
