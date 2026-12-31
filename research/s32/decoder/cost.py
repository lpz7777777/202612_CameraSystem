"""Offline ARM instruction count for 1728x8 independently decodable tiles."""
from prove import here,root,s30,parse,sample,tables
from pathlib import Path
import ctypes as C
import tempfile,subprocess,sys,json
sys.path.insert(0,str(root/'firmware/s11/jpeg/tests'))
from arm import Arm,ARENA,WRITE
from io import BytesIO
import unicorn.unicorn as un
from unicorn import UC_HOOK_BLOCK

source=r"""
#include "stitch.c"
static int group(struct reader *r,struct stitch *w,int *predict) {
  for(unsigned m=0;m<108;m++){
    if(!block(r,w,predict,0,!m)||!block(r,w,predict,0,0)||
       !block(r,w,predict+1,1,!m)||!block(r,w,predict+2,2,!m)) return 0;
  }
  return drain(r,w);
}
static struct reader src;
static int pred[3];
static struct stitch w;
static st_sink output;
int setup(unsigned char *p,unsigned n,st_sink cb){
    src=(struct reader){p,p+n,0,0,0};output=cb;return 1;
}
int one(void){
    w.sink=output;
    w.word=w.bits=w.pos=0;
    w.dc[0]=w.dc[1]=w.dc[2]=0;
    return group(&src,&w,pred) && put(&w,255,(8-w.bits)&7) && flush(&w);
}
int join(unsigned char *p,unsigned n,unsigned i){
    struct reader in={p,p+n,0,0,0};
    int zero[3]={0,0,0};
    if(!i){
       w.word=w.bits=w.pos=0;
       w.dc[0]=w.dc[1]=w.dc[2]=0;
    }
    if(!group(&in,&w,zero)||in.p!=in.end||in.available>7) return 0;
    for(int j=0;j<3;j++) w.dc[j]=zero[j];
    if(i==1295) return (src.p==src.end && src.available<8 &&
                         put(&w,src.word,src.available) && flush(&w));
    return 1;
}
"""
def main():
 with tempfile.TemporaryDirectory(prefix='cost-') as td:
    tmp=Path(td)
    ref,ht,_,_=parse(sample)
    tables.generate(ref,tmp/'profile.h')
    (tmp/'source.c').write_text(source)
    subprocess.run(['arm-none-eabi-gcc','-O3','-mcpu=arm946e-s','-marm','-mfloat-abi=soft',
        '-ffreestanding','-nostdlib','-I',s30,'-I',td,'-Wl,-Ttext=0x10000,-esetup','-o','cost.elf','source.c'],cwd=tmp,check=True)
    subprocess.run(['gcc','-O3','-shared','-fPIC','-x','c','-','-o','total.so'],input=
        '#include <stdint.h>\nvoid count(void *u,uint64_t a,uint32_t n,uint64_t *v){*v+=n/4;}',
        cwd=tmp,text=True,check=True)
    lib=C.CDLL(str(tmp/'total.so'))
    reports=[]
    for p in (sample.parents[1]/'pre3200/IMG_3200.JPG',sample):
        core,h,b,sof=parse(p)
        assert h==ht
        buf=(C.c_uint64*1)()
        arm=Arm(tmp/'cost.elf')
        hook=un.uc_hook_h()
        assert un._uc.uc_hook_add(arm.uc._uch,C.byref(hook),UC_HOOK_BLOCK,lib.count,C.byref(buf),0x10000,0x7ffff)==0
        arm.short=0
        scan=b[2+len(core):-2]
        # Map once for the emulated input. This is not an in-camera allocation.
        arm.uc.mem_map(0x400000,0x1000000)
        arm.uc.mem_write(0x400000,scan)
        assert arm.call('setup',0x400000,len(scan),WRITE)==1
        tiles=[]
        for i in range(1296):
            arm.out=BytesIO()
            assert arm.call('one')==1
            tiles.append(arm.out.getvalue())
        split=buf[0]
        arm.out=BytesIO()
        for i,t in enumerate(tiles):
            arm.uc.mem_write(ARENA,t)
            assert arm.call('join',ARENA,len(t),i)==1
        assert scan==arm.out.getvalue()
        reports.append(dict(case=p.parent.name,split_slots=split,join_slots=buf[0]-split,byte_exact=True))
        print(reports[-1],flush=True)
    (here/'cost.json').write_text(json.dumps(reports,indent=2)+'\n')
if __name__=='__main__':main()
