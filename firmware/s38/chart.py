"""Deterministic, non-photographic baseline 4:2:2 test pattern. Never accepts files as camera input."""
import io, hashlib
from pathlib import Path
from PIL import Image
def color(col,row):
    return 48+16*((col+row*3)%10), 96+8*((col*5+row)%9), 100+8*((col+row*2)%8)
def chart():
    im=Image.new("YCbCr",(160,120))
    for y in range(15):
        for x in range(10):
            im.paste(color(x,y),(x*16,y*8,x*16+16,y*8+8))
    f=io.BytesIO()
    im.save(f,"JPEG",subsampling=1,quality=100,optimize=False,progressive=False)
    a=f.getvalue()
    assert a[:4]==b'\xff\xd8\xff\xe0'
    a=a[:2]+a[4+int.from_bytes(a[4:6],'big'):]
    assert a.find(b'\xff\xda')==591
    a=a[:4]+b'\x00\x84'+a[6:71]+a[75:161]+b'\x01\xa2'+a[163:192]+a[196:375]+a[379:408]+a[412:]
    assert a[:4]==b'\xff\xd8\xff\xdb' and a[-2:]==b'\xff\xd9' and a.find(b'\xff\xda')==575
    return a
if __name__=='__main__':
    f=chart()
    print(len(f),hashlib.sha256(f).hexdigest())
    (Path(__file__).parent/'chart.h').write_bytes(('static const unsigned char chart38[] = {\n'+
        ''.join(','.join(map(str,f[i:i+24]))+',\n' for i in range(0,len(f),24))+'};\n').encode())
