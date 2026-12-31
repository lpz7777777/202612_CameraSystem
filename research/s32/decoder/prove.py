"""From project root in WSL. Shipped IJG and trusted local photos, no USB."""
from pathlib import Path
import tempfile,subprocess,sys,hashlib,json
here=Path(__file__).resolve().parent
root=here.parents[2]
s30=root/'research/s30/stripes'
sys.path.insert(0,str(s30))
import tables
def sha(b):return hashlib.sha256(b).hexdigest()
src=root/'private/organization/s31-tests'
sample=src/'post3200/IMG_3200.JPG'
def parse(p):
 b=p.read_bytes()
 assert b[:2]==b'\xff\xd8' and b[-2:]==b'\xff\xd9'
 i=2;core=b'';ht={};sof=None
 while True:
  tag=b[i+1];j=i+2+int.from_bytes(b[i+2:i+4],'big')
  assert b[i]==255 and i+4<=j<=len(b)
  if not 224<=tag<=239:
   assert tag in (192,196,219,218)
   if tag==192:
    assert sof is None and b[i+4:j].hex()=='080d80144003012100021101031101'
    sof=2+len(core)
   if tag==196:
    a=i+4
    while a<j:
     z=a+17+sum(b[a+1:a+17]);assert z<=j and b[a] not in ht
     ht[b[a]]=b[a:z];a=z
   if tag==218:assert b[i+4:j].hex()=='03010002110311003f00'
   core+=b[i:j]
  i=j
  if tag==218:break
 assert sof and len(core)<4094 and set(ht)=={0,1,16,17}
 return core,ht,b'\xff\xd8'+core+b[i:],sof
def main():
 a=root/'firmware/s11/jpeg/jpegsrc.v10.tar.gz'
 assert sha(a.read_bytes())=='8b9eaa13242690ebd03e1728ab1edf97a81a78ed6e83624d493655f31ac95ab5'
 with tempfile.TemporaryDirectory(prefix='d5-') as temp:
  work=Path(temp)
  def run(args,where=work,**kw):
   return subprocess.run(args,check=True,cwd=where,stdout=subprocess.PIPE,**kw).stdout
  run(['tar','-xzf',a,'--no-same-owner'])
  j=work/'jpeg-10'
  run(['bash','configure','--disable-shared','--enable-static'],j)
  run(['make','-j6','libjpeg.la'],j)
  ref,ht,_,_=parse(sample)
  tables.generate(ref,work/'profile.h')
  run(['gcc','-O3','-std=c11','-Wall','-Werror','-I',work,'-I',j,'-I',s30,here/'tiles.c',j/'.libs/libjpeg.a','-lm','-o','tiles'])
  rows=[]
  for name,p in [('Canon 3200',src/'pre3200/IMG_3200.JPG'),('Studio 3200',sample),
                 ('Studio 3203',root/'private/organization/s32-tests/post3203/IMG_3203.JPG'),
                 ('Studio 3204',root/'private/organization/s32-tests/post3204/IMG_3204.JPG')]:
   core,ht2,b,sof=parse(p)
   assert ht==ht2
   for k in (1,2,3,4):
    out=run([work/'tiles',str(len(b)),str(len(core)+2),str(sof),str(k)],input=b)
    data=dict(zip(('width','tiles','cap','maximum','total','samples'),map(int,out.split())))
    assert data['samples']==35831808
    print(name,data,flush=True)
    rows.append(dict(name=name,scan_and_core_sha256=sha(b),**data))
  (here/'results.json').write_text(json.dumps(rows,indent=2)+'\n')
if __name__=='__main__':main()
