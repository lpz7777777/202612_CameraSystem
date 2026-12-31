"""Bind the active film bank to the same pending-ticket hashes as the device."""
from pathlib import Path
import re,struct,sys
def fnv(data):
    h=2166136261
    for b in data:h=((h^b)*16777619)&0xffffffff
    return h
def validate(b,i):
    if not (1<=i<=10 and len(b)==215686 and b[:7]==b'S11F\x01\x40\x21' and b[7]==i
        and struct.unpack_from('<II',b,8)==(len(b),35937) and max(b[20:23])<=100
        and b[23]<=1 and b[27]==100 and fnv(b[:16]+b[20:])==int.from_bytes(b[16:20],'little')):
        raise ValueError(f'Invalid film #{i}')
    return fnv(b)
if __name__=='__main__':
    src=Path(sys.argv[1])
    pending=Path('src/pending.inc')
    text=pending.read_text()
    values=[]
    for i in range(1,11):
        name=f'{i:02d}.BIN'
        data=(src/name).read_bytes()
        values.append(validate(data,i))
        Path('bank').mkdir(exist_ok=True)
        Path('bank',name).write_bytes(data)
    text,n=re.subn(r'static const unsigned hash\[\]=\{0,344858026u,[^}]+\};',
                    'static const unsigned hash[]={0,'+','.join(f'{h}u' for h in values)+'};',text)
    if n!=1 or not all(values):raise SystemExit("Unexpected recipe table")
    pending.write_text(text)
