"""S37 single-probe block report and optional local reference pair."""
import json
import struct
import link_client as link
from link_client import guard

ITEM=0x81200537
SIZE=6208
STEP=16384

def unpack(data,identity):
    guard(len(data)==SIZE,'S37 报告长度异常')
    magic,seq,serial,file,mask,fail,jpg,raw,*reserved=struct.unpack_from('<16I',data)
    guard(magic==0x37334d53 and 0<seq<0x7fffffff and serial and 1<=file<=9999 and
          (seq,serial,file)==tuple(identity[k] for k in ('seq','serial','file')),'S37 样本与照片不对应')
    guard(max(mask,fail)<1<<24 and not (mask&fail) and not any(reserved)
          and all(v==0 or 8192<=v<=67108864 for v in (jpg,raw)), 'S37 报告字段越界')
    out=dict(seq=seq,serial=serial,file=file,mask=mask,fail=fail,jpg=jpg,raw=raw)
    groups=[dict(file=file,blocks=[]) for _ in range(2)]
    for i in range(24):
        block=data[64+i*256:320+i*256]
        if not (mask>>i)&1:
            guard(not any(block),'未采到的区块含未知数据')
            continue
        dec=i>=16
        x,y=(112+240*(i-16),40+160*(i-16)) if dec else (320+640*(i%8),104+216*i)
        groups[dec]['blocks'].append(dict(x=x,y=y,uyvy=block.hex()))
    return out,*groups

def reference(session,item,size):
    guard(item in (ITEM+1,ITEM+2) and 8192<=size<=67108864,'无对应备份')
    parts=bytearray()
    for off in range(0,size,STEP):
        n=min(STEP,size-off)
        b=session.call(6,item,off,n)
        guard(len(b)==n,'原始文件读取不完整')
        parts.extend(b)
    guard(parts.startswith(b'\xff\xd8') and parts.endswith(b'\xff\xd9') if item==ITEM+1 else
          parts.startswith(b'II*\0') and parts[8:12]==b'CR\x02\x00','原始备份类型不匹配')
    return bytes(parts)

def read(session,identity,folder,originals=False):
    state,enc,dec=unpack(session.call(6,ITEM,0,SIZE),identity)
    for name,record in [('blocks.json',state),('r28.json',enc),('w18.json',dec)]:
        link.persist(folder,name,json.dumps(record,indent=2).encode())
    print('MCUs R28/W18',len(enc['blocks']),len(dec['blocks']),'fail',hex(state['fail']),flush=True)
    if originals:
        guard(state['jpg'] and state['raw'],'缺少同号原始备份')
        for item,key,name in [(ITEM+1,'jpg','source.JPG'),(ITEM+2,'raw','source.CR2')]:
            data=reference(session,item,state[key])
            link.persist(folder,name,data)
            print('Verified readback',name,len(data),link.sha(data).hex(),flush=True)
    return state
