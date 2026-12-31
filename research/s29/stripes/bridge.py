# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated host IJG and ARM release fixtures. No camera I/O."""
from pathlib import Path
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import ctypes as C
import os, subprocess, sys, tarfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
ORG=ROOT/'private/organization'
JPEG=ROOT/'firmware/s11/jpeg'
W,H=5184,3456

def require(ok,msg):
    if not ok: raise ValueError(msg)

def hash256(b):
    return sha256(b).hexdigest()

def build(tmp):
    src=JPEG/'jpegsrc.v10.tar.gz'
    require(hash256(src.read_bytes())=='8b9eaa13242690ebd03e1728ab1edf97a81a78ed6e83624d493655f31ac95ab5','IJG source')
    with tarfile.open(src) as t:
        for m in t:
            p=Path(m.name)
            if m.isfile() and p.parent==Path('jpeg-10') and p.suffix in ('.h','.c'):
                (tmp/p.name).write_bytes(t.extractfile(m).read())
    (tmp/'jconfig.h').write_bytes((JPEG/'jconfig.h').read_bytes())
    sources=[p.name for p in sorted(tmp.glob('j*.c')) if p.name not in
             ('jpegtran.c','jmemansi.c','jmemname.c','jmemdos.c','jmemmac.c')]
    env=dict(os.environ,TMPDIR=str(tmp))
    subprocess.run(['gcc','-O2','-std=gnu11','-fPIC','-shared','-fwrapv','-fno-strict-aliasing',
                    '-I.','-Wl,-Bsymbolic,-z,defs','-o','test.so',HERE/'probe.c',HERE/'quantized.c',*sources],
                    cwd=tmp,env=env,check=True)
    subprocess.run(['bash','firmware/s28/accel/link.sh',tmp,'--release'],cwd=ROOT,env=env,check=True)

class Host:
    def __init__(self,tmp):
        so=self.so=C.CDLL(str(tmp/'test.so'))
        P,N,I=C.c_void_p,C.c_size_t,C.c_int
        so.encode.argtypes=[P,I,I,C.c_uint,C.POINTER(P)]
        so.encode.restype=N
        so.drop.argtypes=[P]
        so.drop.restype=None
        so.pack.argtypes=[P,I,I,P]
        so.compare.argtypes=[P,N,P,N,I]

    def encode(self,src,rows,packed=True,restart=0):
        n=W*rows*(2 if packed else 3)
        require(len(src)==n and 0<rows<=H and rows%8==0 and 0<=restart<=65535,'raw dimensions')
        p=C.c_void_p()
        try:
            size=self.so.encode(src,rows,packed,restart,C.byref(p))
            require(size>0 and p.value,'IJG encode')
            return C.string_at(p,size)
        finally:
            self.so.drop(p)

    def pack(self,rgb,round_up=False):
        h=len(rgb)//(3*W)
        require(0<h<=H and h*3*W==len(rgb),'RGB rows')
        out=C.create_string_buffer(h*2*W)
        require(self.so.pack(rgb,h,int(round_up),out),'422 pack')
        return out.raw

    def compare(self,src,test,fancy=True):
        n=self.so.compare(src,len(src),test,len(test),int(fancy))
        require(n>=0,'decoder warning')
        return n

def archive(frame):
    require(3166<=frame<=3177,'frame')
    v=27 if frame<3172 else 28
    card=ORG/f's{v}-field/card'
    film=card/'ML/FILM'
    release=ROOT/f'build/700D.115-s{v}/ML/FILM'
    expected={s[66:]:s[:64] for s in (ROOT/f'firmware/s{v}/release.sha256').read_text().splitlines()}
    name=f'100CANON/IMG_{frame}.JPG'
    for f in ('01.BIN','JSTREAM.MO'):
        require(hash256((film/f).read_bytes())==expected['ML/FILM/'+f]==hash256((release/f).read_bytes()),'release '+f)
    row,=[s for s in (film/f'S{v}.LOG').read_text().splitlines() if name in s]
    require('film=01 E00' in row and 'raw=1 ' in row and 'outcome=1 ' in row,'incomplete field result')
    return v,(film/'BACKUP'/name).read_bytes(),(card/'DCIM'/name).read_bytes(),(film/'01.BIN').read_bytes()

def rgb_capture(tmp,v,src,expected,stock):
    """Collect exactly the rows handed to js_write in an unmodified ARM run."""
    sys.path[:0]=[str(ORG),str(JPEG/'tests')]
    import diagnose_s12_jpeg as tests
    from arm import Arm
    class Capture(Arm):
        def call(self,name,*args):
            if name=='js_write':
                buf.extend(self.uc.mem_read(args[1],W*3))
            return super().call(name,*args)
    tests.LUT_ID=1
    buf=bytearray()
    target=tests.Target.__new__(tests.Target)
    target.size=256*1024
    target.a=a=Capture(str(tmp/f's{v}.elf'))
    a.uc.mem_map(target.WORK,0x200000)
    with redirect_stdout(StringIO()):
        target.run(src,stock,expected)
    require(len(buf)==3*W*H and a.out.getvalue()==expected,'ARM output mismatch')
    return bytes(buf)
