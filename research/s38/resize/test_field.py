"""Offline WPD contract tests, no device needed."""
from field import wire,render,handle,block
import unittest,io
from PIL import Image
class Loop(unittest.TestCase):
    def invoke(self,fault):
        log=[]
        self.log=log
        f=io.BytesIO()
        Image.new('RGB',(640,480)).save(f,'JPEG',quality=95)
        src=f.getvalue()
        if fault=='EOI':src=src[:-4]
        def send(cmd,req):
            op=req.get(wire.OP)
            log.append(op if op else cmd)
            if op==0x912d:
                self.assertEqual(req[wire.ARGS],[handle,640,480,2097152])
                if fault=='busy':return {wire.CODE:0x2019}
                if fault=='USB':raise OSError()
                return {wire.CODE:0x2001,wire.PARAMS:[640,480,2097152 if fault=='cap' else len(src)]}
            if op==0x912e:
                self.assertEqual(req[wire.ARGS],[handle,0,len(src)])
                return {wire.COOKIE:'TEST',wire.TOTAL:len(src)+(fault=='size')}
            if op==0x912f:
                self.assertEqual(req[wire.ARGS],[handle])
                return {wire.CODE:0x2002 if fault=='release' else 0x2001}
            if cmd==wire.READ:
                if fault=='read':raise OSError()
                return {wire.GOT:len(src),wire.BLOCK:src}
            if cmd==wire.END:return {wire.CODE:0x2001}
            self.fail()
        self.assertEqual(render(send,'small',{}),src)
    def test_ok(self):
        self.invoke('')
        self.assertEqual(self.log,[0x912d,0x912e,wire.READ,wire.END,0x912f])
    def test_fail(self):
        for f in ['busy','USB','cap','EOI','size','read','release']:
            with self.subTest(f=f):
                with self.assertRaises((RuntimeError,OSError)):self.invoke(f)
                self.assertEqual(self.log.count(0x912f),int(f not in ('busy','USB')))
                self.assertEqual(self.log.count(wire.END),self.log.count(0x912e))
                self.assertEqual(self.log.count(0x912d),1)
    def test_bound(self):
        for args in [(-1,1,1),(0,0,1),(1,5,5),(0,16385,16385),(0,1,4194305)]:
            with self.assertRaises(RuntimeError):block(None,*args)
if __name__=='__main__':unittest.main()
