"""Compare complete ARM entropy blocks to an independent bitstring oracle."""
from pathlib import Path
import sys,random,struct
root=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(root/'firmware/s11/jpeg/tests'),str(root/'research/s31/accel')]
from arm import Arm
from strip_bound import parse,tables
def code(tab,token):
    return tab[token][:len(tab[token])-(token&15)]
def value(v):
    n=abs(v).bit_length()
    return bin((v if v>0 else v-1)&((1<<n)-1))[2:].zfill(n) if n else ''
def table(t,pair):
    out=bytearray(1280)
    for k in t:
        w=code(t,k)
        struct.pack_into('<H',out,512+2*k,int(w,2))
        out[1024+k]=len(w)
    if pair:
        for i in range(8):
            for n in range(-8,8):
                if not n: continue
                v=value(n)
                bits=code(t,16*i+len(v))+v
                struct.pack_into('<I',out,4*(16*i+8+n),(int(bits,2)<<5)|len(bits))
    return bytes(out)

def expected(block,dc,ac,header):
    v=value(block[0])
    bits=header+code(dc,len(v))+v
    run=0
    for x in block[1:]:
        if x:
            while run>=16:
                bits+=code(ac,240)
                run-=16
            v=value(x)
            bits+=code(ac,16*run+len(v))+v
            run=0
        else: run+=1
    if run: bits+=code(ac,0)
    k=len(bits)//8
    b=int(bits[:8*k] or '0',2).to_bytes(k,'big').replace(b'\xff',b'\xff\0')
    return b,bits[8*k:]

def main(d):
    cpus=[Arm(d/(v+'.elf')) for v in ('orig','s28')]
    st,src,out,tab1,tab2=0x80000,0x81000,0x82010,0x83000,0x84000
    t=tables(parse((root/'private/organization/s29a-field/card/DCIM/100CANON/IMG_3178.JPG').read_bytes()).core)
    r=random.Random(70031)
    count=0
    for key in [0,1]:
        dc,ac=t[key],t[key+16]
        for a in cpus:
            a.uc.mem_write(tab1,table(dc,False))
            a.uc.mem_write(tab2,table(ac,True))
        for last in range(64):
            for n in range(8):
                for mode in range(3):
                    blk=[0]*64
                    blk[0]=r.choice([0,2047,-2047,1,-1]) if mode else 0
                    if mode==2: blk[1:1+last]=[r.randint(-511,511) for _ in range(last)]
                    if last: blk[last]=r.choice([1,-1,7,-8,8,-9,511,-511])
                    header='1'*n
                    full,end=expected(blk,dc,ac,header)
                    for a in cpus:
                        u=a.uc
                        u.mem_write(st,struct.pack('<4I',out,400,((1<<n)-1)<<(24-n),n))
                        u.mem_write(src,struct.pack('<64h',*blk))
                        u.mem_write(out-16,b'\xa5'*432)
                        assert a.call('s21_pack',st,src,0,tab1,tab2)==1,(last,n,mode,key)
                        ptr,rem,buf,left=struct.unpack('<4I',u.mem_read(st,16))
                        assert ptr==out+len(full) and rem==400-len(full)
                        assert left==len(end) and ((buf&0xffffff)>>(24-left))==int(end or '0',2),(last,n,mode,blk[0],left,end,hex(buf),full[:16])
                        assert u.mem_read(out-16,432)==b'\xa5'*16+full+b'\xa5'*(416-len(full))
                    count+=1
        # Category 10, length 16+10>25 requests the ordinary IJG fallback.
        # Nothing has been committed to the original state on this path.
        sym=next(x for x in ac if len(ac[x])>25)
        v=[0]*64
        v[1+(sym>>4)]=1023
        for a in cpus:
            original=struct.pack('<4I',out,400,0,0)
            a.uc.mem_write(st,original)
            a.uc.mem_write(src,struct.pack('<64h',*v))
            assert not a.call('s21_pack',st,src,0,tab1,tab2)
            assert a.uc.mem_read(st,16)==original
    print('PASS category-10 overlength IJG fallback leaves output cursor unchanged')
    print('PASS both ARM encoders vs bitstring oracle:',count,'blocks, both tables, 0..7 pending bits, positions DC..63')
if __name__=='__main__':main(Path(sys.argv[1]))
