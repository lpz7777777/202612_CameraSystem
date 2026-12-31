"""Direct S31/S32 ARM comparison for arbitrary RGB peak and luma combinations."""
from pathlib import Path
import struct
import sys

if not __debug__: raise RuntimeError("Use assertions")
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'firmware/s11/jpeg/tests'))
from arm import Arm

d=Path(sys.argv[1])
pair=[Arm(d/(key+'.elf')) for key in ('orig','s28')]
src,details,spread,dst,coord,planes,lut=(
    0x80000,0xc0000,0x100000,0x140020,0x180000,0x181000,0x182000)
count=256*256
pack=lambda entries:struct.pack(f'<{count}I',*(x&0xffffffff for x in entries))
inputs=bytes(c for peak in range(256) for y in range(256)
             for c in ((peak,peak//2,0),(0,peak,peak//3),(peak//4,0,peak))[y%3]+(y,))
coefficients=b''.join(struct.pack('<I',((x%11-5)*113<<17)&0xffffffff)
                     for x in range(3*256))
guard=b'\xa7'*32
light=struct.unpack('<256I',pair[0].uc.mem_read(pair[0].syms['sf25_light'],1024))
assert all(x>>16==0 for x in light[:116])
base=[((light[peak]&65535)*(light[y]>>16)+2048)>>12
      for peak in range(256) for y in range(256)]
for cpu in pair:
    assert list(struct.unpack('<256I',cpu.uc.mem_read(cpu.syms['sf25_light'],1024)))==list(light)
    cpu.uc.mem_write(src,inputs)
    cpu.uc.mem_write(coord,coefficients)
    cpu.uc.mem_write(planes,struct.pack('<I',lut)*256)

total=0
for variant in ('sf_color_arm','sf27_color_arm','sf31_color_arm','sf31p_color_arm'):
    split=variant in ('sf27_color_arm','sf31p_color_arm')
    wide=variant.startswith('sf31')
    terms=pack((((i*37)%32001-16000) << (16 if wide else 0)) for i in range(count))
    for choice in (-4096,-1,0,1,3,97,4096):
        values=pack(max(0,min(4096,x+choice)) for x in base)
        out=[]
        for cpu in pair:
            m=cpu.uc
            m.mem_write(lut,struct.pack('<3H',0,26890,65535))
            m.mem_write(details,terms)
            m.mem_write(spread,values)
            m.mem_write(dst-32,guard+bytes(count*3)+guard)
            table=cpu.syms['sf25_light']
            cpu.call(variant,src,dst,details,spread,count,coord,planes if split else lut,523,table,table)
            assert m.mem_read(dst-32,32)==guard and m.mem_read(dst+3*count,32)==guard
            out.append(bytes(m.mem_read(dst,3*count)))
        assert out[0]==out[1],(variant,choice)
        total+=count
print('PASS all 256x256 peak/luma pairs, seven fringe cases, four ARM kernels,',total,'RGB pixels, canaries')
