#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Single-case offline differential. No camera, no ADC, no mounted media."""
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json,sys,subprocess,struct
import ctypes as ct
import unicorn.unicorn as un
from unicorn import UC_HOOK_BLOCK, UC_PROT_NONE
from elftools.elf.elffile import ELFFile
from generate import root
from bandcheck import Bands
sys.path[:0]=[str(root/s) for s in ('firmware/s11/jpeg/tests','firmware/s28/color')]
from arm import Arm,STACK
from pages import pages
OUT=root/'private/organization/s38-tests/bridge'
W,H=5184,3456
BIN=0x180000
WORK=0x400000
ROW,TMP,DST=0x100000,0x108000,0x110000
GUARD=b'\x83'*64
def read(path):return json.loads(path.read_text('utf-8-sig'))
def digest(file):return sha256(file.read_bytes()).hexdigest()

class Branch:
    def __init__(self,work,kind):
        self.kind=kind
        elf=work/(kind+'.elf')
        self.arm=a=Arm(elf)
        self.vm=m=a.uc
        m.mem_map(WORK,0x200000)
        self.call=a.call
        self.stats=(ct.c_uint64*10)()
        self.counter=ct.CDLL(str(work/'counter.so'))
        self.hook=un.uc_hook_h()
        with elf.open('rb') as fp:
            im=ELFFile(fp)
            syms=im.get_section_by_name('.symtab')
            def region(name,i):
                s,=syms.get_symbol_by_name(name)
                self.stats[i]=s['st_value']
                self.stats[i+1]=s['st_value']+s['st_size']
                assert s['st_size'] and not s['st_value']%4
            region('s35_pack' if kind=='reference' else 's38_pack',2)
            region('sf21_store' if kind=='reference' else 's38_store',5)
            if kind=='reference':region('s35_fast_unpack',8)
        assert un._uc.uc_hook_add(m._uch,ct.byref(self.hook),UC_HOOK_BLOCK,self.counter.count,
                                ct.byref(self.stats),0x10000,0x7ffff)==0
        if kind=='reference':self.call('s35_setup')
    def start(self,lut,parts,seed,film=8):
        m=self.vm
        n=self.call('film_workspace',W,H)
        assert 0<n<=1048576
        self.workbytes=n
        if parts==3:
            m.mem_map(0x600000,0x100000)
            data,g=pages(m,lut,[11]*3,0x600000,seed)
            m.mem_protect(BIN+4096,0x35000,UC_PROT_NONE)
            length=len(data)|0x80000000
        else:
            assert parts==1
            data,g=lut,[]
            length=len(data)
        m.mem_write(BIN,data)
        self.guards=g+[(BIN,data)]
        self.cap=3*W if self.kind=='reference' else 384
        for p,length2 in [(ROW,2*W),(DST,2*W),(TMP,self.cap),(WORK,n)]:
            for k in [p-len(GUARD),p+length2]:
                if k<WORK and p==WORK:continue
                self.guards.append((k,GUARD))
                m.mem_write(k,GUARD)
        assert self.call('film_init',WORK,n,BIN,length,film,W,H)==1
        if self.kind=='direct':
            n0=m.mem_read(WORK,n)
            for a in [(0,DST,TMP,0,2*W,384),(ROW,DST,TMP,W*2-1,W*2,384),
                      (ROW,DST,TMP,2*W,W*2-1,384),(ROW,DST,TMP,2*W,W*2,383),
                      (ROW,DST,0,2*W,2*W,384),(ROW,0,TMP,W*2,W*2,384)]:
                assert self.call('s38_row',WORK,*a)==0xffffffff
            assert n0==m.mem_read(WORK,n)
        m.mem_write(STACK-16384,b'\xa7'*16384)
        self.init_cost=self.stats[0]
        for i in (0,1,4,7):self.stats[i]=0
        self.calls=0
    def check(self,full=False):
        for k,v in self.guards:
            if full or len(v)<=64:
                assert self.vm.mem_read(k,len(v))==v,(self.kind,k)
    def next(self,packed,alias=False):
        m=self.vm; self.calls+=1
        if packed:
            assert len(packed)==2*W
            m.mem_write(ROW,packed)
        target=ROW if alias else DST
        if self.kind=='direct':
            ret=self.call('s38_row',WORK,ROW if packed else 0,target,TMP,len(packed),2*W,self.cap)
        else:
            if packed:self.call('s35_fast_unpack',ROW,TMP,W)
            ret=self.call('film_row',WORK,TMP if packed else 0,TMP)
            if ret==1:self.call('s35_pack',TMP,target,W)
        assert ret in [0,1],(self.kind,ret,self.calls)
        self.check()
        if packed and (not alias or not ret):assert m.mem_read(ROW,len(packed))==packed
        return bytes(m.mem_read(target,2*W)) if ret else b''
    def report(self):
        self.check(True)
        stack=bytes(self.vm.mem_read(STACK-16384,16384))
        st=self.stats
        return dict(slots=st[0],pack=st[1],store=st[4],unpack=st[7],bridge=st[1]+st[4]+st[7],
                    setup=self.init_cost,context=self.workbytes,scratch=self.cap,calls=self.calls,
                    touched_stack_bytes=len(stack.lstrip(b'\xa7')))

def source(n):
    if n in (3163,3171):
        path=root/'private/organization/s27-field/card'
        name=f'IMG_{n}.JPG'
        src=path/'ML/FILM/BACKUP/100CANON'/name
        target=path/'DCIM/100CANON'/name
        base=root/'build/700D.115-s37a/ML/FILM'
        ident={3163:('31cec2b69f2cdbc8b487b7a321fb31ba4392b79eced9a067c3483a97005c5b3b',
                     'fd79ba7058f7dfbf9573eeaeafce4e09b0f9f25f54f6e6cf5cf5a4bbe6ebefc3'),
               3171:('d32ee193c3ec1f0255e5714387d51a29562cadbd93891af881034f2c569074b3',
                     'faaa5075d27a35047705f7342b0c39cf6ec86688811521520a3c41b19ae13843')}
        assert (digest(src),digest(target))==ident[n]
        assert digest(base/'01.BIN')==digest(path/'ML/FILM/01.BIN')
        return src,target,(base/'01.BIN').read_bytes(),1,3
    rec=read(root/f'research/s37/color/replay-{n}.json')
    name=rec['photo']
    assert name==f'IMG_{n}.JPG' and rec['complete_jpeg_identical'] and rec['film']==8
    tag='s37a' if rec['version']=='S37.1' else 's37'
    path=root/'private/studio-link/samples'/rec['sample']
    src=path/'source.JPG'
    target=root/f'private/organization/{tag}-tests/post{n}'/name
    assert digest(src)==rec['source_sha256'] and digest(target)==rec['arm_sha256']==rec['camera_sha256']
    base=root/f'build/700D.115-{tag}/ML/FILM'
    assert digest(base/'JSTREAM.MO')==rec['module_sha256'] and digest(base/'08.BIN')==rec['lut_sha256']
    return src,target,(base/'08.BIN').read_bytes(),8,rec['lut_parts']

def run(work,n):
    assert __debug__
    src,target,lut,film,parts=source(n)
    with TemporaryDirectory(prefix='case-',dir=work) as tmp:
        d=Path(tmp)
        raw,render=d/'input.uyvy',d/'graded.uyvy'
        subprocess.run([work/'decode',src,'/dev/null',raw],check=True,cwd=d)
        assert raw.stat().st_size==2*W*H
        ref,direct=[Branch(work,k) for k in ('reference','direct')]
        for branch in [ref,direct]:branch.start(lut,parts,n,film)
        assert ref.workbytes==direct.workbytes
        bands=Bands(direct,n)
        count=checks=delay=0
        with raw.open('rb') as inp,render.open('wb') as out:
            for y in range(2*H):
                row=inp.read(W*2) if y<H else b''
                a=ref.next(row)
                b=bands.next(direct,row)
                if a!=b:raise ValueError((y,len(a),len(b),next((i for i,(x,z) in enumerate(zip(a,b)) if x!=z),-1)))
                if y<2 or y%128==0 or count==H-1:
                    x=ref.vm.mem_read(WORK,ref.workbytes)
                    z=direct.vm.mem_read(WORK,direct.workbytes)
                    if x!=z:raise ValueError(('context',y,next(i for i,(a1,b1) in enumerate(zip(x,z)) if a1!=b1)))
                    checks+=1
                if b:
                    if not count:delay=y
                    count+=1
                    if count%8==0:bands.consume(out)
                    if count==H:break
        assert render.stat().st_size==2*W*H and count==H and bands.views==1296
        baseline,candidate=[b.report() for b in (ref,direct)]
        assert direct.call('s38_row',WORK,0,DST,TMP,0,2*W,384)==0xffffffff
        candidate.update(band_bytes=8*2*W,state_including_scratch=408,view_bytes=24,views=bands.views)
        c=subprocess.run([work/'tiles',render,target],check=True,cwd=d,stdout=subprocess.PIPE)
        scan,tiles,high,samples=map(int,c.stdout.split())
        assert tiles==1296 and samples==2*W*H
        profile=dict(frame=n,film=film,lut_parts=parts,source=digest(src),camera=digest(target),
                     raster_samples=2*W*H,graded_uyvy=digest(render),context_comparisons=checks,
                     reference=baseline,direct=candidate,lookahead=delay,tiles=tiles,max_tile_bytes=high,
                     entropy_matched=scan,raw_io_or_hardware=False,
                     slot_reduction=round(100*(1-candidate['slots']/baseline['slots']),4),
                     egress_reduction=round(100*(1-candidate["pack"]/baseline["pack"]),4),
                     ingress_reduction=round(100*(1-candidate['store']/(baseline['unpack']+baseline['store'])),4))
        (OUT/f'{n}.json').write_text(json.dumps(profile,indent=2)+'\n')
        print('PASS',n,profile['slot_reduction'],profile['ingress_reduction'],flush=True)
if __name__=='__main__':run(Path(sys.argv[1]).resolve(),int(sys.argv[2]))
