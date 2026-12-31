"""Same-photo offline A/B. Only the final film module runs in ARM emulation.
JP arithmetic is replaced by the independent IJG planar implementation.
"""
from pathlib import Path
from hashlib import sha256
import subprocess,sys,tempfile,json,io,contextlib
here=Path(__file__).resolve().parent
root=here.parents[2]
sys.path[:0]=[str(root/'firmware/s28/accel'),str(root/'research/s34/encode')]
from segments import Camera,pages,tests,UC_PROT_NONE
from pictures import runs,prove,frame
assert __debug__
archive=root/'private/organization/s31-tests'
source=archive/'pre3200/IMG_3200.JPG'
target=archive/'post3200/IMG_3200.JPG'
stock=root/'build/700D.115-s35/ML/FILM'
tar=root/'firmware/s11/jpeg/jpegsrc.v10.tar.gz'
def digest(p):return sha256(p.read_bytes()).hexdigest()
assert digest(tar)=='8b9eaa13242690ebd03e1728ab1edf97a81a78ed6e83624d493655f31ac95ab5'
assert digest(source)=='d53f45b013997e959b36d4cd39a5cbcfc24b11467704d6d15fba5a170421d85d'
assert digest(target)=='1fca5cb98d672aabb3e3b940b41a0c793c50e7e35d1b8d45d03cfc66391dcb1d'
W,H=5184,3456
number=3200
film=8
if '--gold' in sys.argv:
    number=int(sys.argv[sys.argv.index('--gold')+1])
    hashes={3163:('31cec2b69f2cdbc8b487b7a321fb31ba4392b79eced9a067c3483a97005c5b3b',
                   'fd79ba7058f7dfbf9573eeaeafce4e09b0f9f25f54f6e6cf5cf5a4bbe6ebefc3'),
            3171:('d32ee193c3ec1f0255e5714387d51a29562cadbd93891af881034f2c569074b3',
                   'faaa5075d27a35047705f7342b0c39cf6ec86688811521520a3c41b19ae13843')}
    film=1
    card=root/'private/organization/s27-field/card'
    source=card/'ML/FILM/BACKUP/100CANON'/f'IMG_{number}.JPG'
    target=card/'DCIM/100CANON'/source.name
    assert hashes[number]==(digest(source),digest(target))
    assert digest(card/'ML/FILM/01.BIN')==digest(stock/'01.BIN')
class Shadow(Camera):
    read_rows=written=diff=worst=0
    def call(self,name,*args):
        if name=='js_write':
            graded.write(self.uc.mem_read(args[1],W*3))
            self.written+=1
        result=super().call(name,*args)
        if name=='js_read':
            row=raw.read(W*3)
            assert len(row)==W*3
            original=self.uc.mem_read(args[1],W*3)
            if row!=original:
                self.diff+=sum(x!=y for x,y in zip(row,original))
                self.worst=max(self.worst,max(abs(x-y) for x,y in zip(row,original)))
            self.read_rows+=1
            # Exercise the candidate through the actual ARM film code.
            self.uc.mem_write(args[1],row)
        return result

with tempfile.TemporaryDirectory(prefix='s35-pair-') as temp:
    d=Path(temp)
    def run(cmd,cwd=d):
        return subprocess.run(cmd,cwd=cwd,stdout=subprocess.PIPE,check=True,timeout=180).stdout
    def build(name,convert):
        run(['gcc','-O2','-std=c11','-Wall','-Werror','-fno-sanitize-recover=all','-fsanitize=undefined',
             '-I',j,'-I',d,'-I',prove.s30,here/(name+'.c'),here/(convert+'.c'),j/'.libs/libjpeg.a','-lm','-o',name])
    run(['tar','-xzf',tar,'--no-same-owner'])
    j=d/'jpeg-10'
    run(['bash','configure','--disable-shared','--enable-static'],j)
    run(['make','-j4','libjpeg.la'],j)
    build('decode','fast')
    run(['./decode',source,'reference.rgb','decoded.uyvy'])
    (d/'jstream.merged').write_bytes((stock/'JSTREAM.MO').read_bytes())
    assert digest(d/'jstream.merged') in (root/'firmware/s35/release.sha256').read_text()
    run(['bash',root/'firmware/s30/accel/link.sh',d],root)
    tests.LUT_ID=film
    obj=tests.Target.__new__(tests.Target)
    obj.size=256*1024
    a=obj.a=Shadow(d/'s28.elf',number)
    a.uc.mem_map(obj.WORK,0x200000)
    a.uc.mem_map(0x600000,0x100000)
    desc,guards=pages(a.uc,(stock/f'{film:02d}.BIN').read_bytes(),[11]*3,0x600000,seed=number)
    a.uc.mem_protect(obj.BIN+4096,0x35000,UC_PROT_NONE)
    with (d/'reference.rgb').open('rb') as raw,(d/'graded.rgb').open('wb') as graded:
        try:
            with contextlib.redirect_stdout(io.StringIO()):obj.run(source.read_bytes(),desc,target.read_bytes())
        finally:print('RGB diagnostic',a.read_rows,a.written,a.diff,a.worst,file=sys.stderr,flush=True)
    assert a.read_rows==a.written==H and not a.diff and not a.worst
    a.finish_checks()
    assert all(a.uc.mem_read(x,len(b))==b for x,b in guards)
    assert a.out.getvalue()==target.read_bytes()
    result=dict(number=number,film=film,source=digest(source),module=digest(stock/'JSTREAM.MO'),arm_result=digest(target),
           bytes=target.stat().st_size,rgb_channels=W*H*3,rgb_different=a.diff,guards=a.checks,
           arm_graded=digest(d/'graded.rgb'),arm_input=digest(d/'reference.rgb'),
           simulated_codec=True,hardware=False)
    if '--input-only' not in sys.argv:
        runs(d)
        prove.tables.generate(frame('post').core,d/'profile.h')
        build('encode','pack')
        result['encoding']=run(['./encode','graded.rgb',target]).decode().strip()
    if '--no-cost' not in sys.argv:
        run(['gcc','-O2','-DS35_BENCH','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',here/'fast.c',here/'exhaust.c',here/'pack.c',here/'unpack.c','-o','exhaust'])
        result['exhaust']=run(['./exhaust']).decode().strip()
        result['conversion']=json.loads(run([sys.executable,'-B',here/'cost.py',d]))
    print(json.dumps(result,indent=2))
