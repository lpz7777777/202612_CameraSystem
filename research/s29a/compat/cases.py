# SPDX-License-Identifier: GPL-2.0-or-later
"""Build 700D test cases only from the two local IMG_3177 archives."""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
ORG=ROOT/'private/organization'
OUT=ORG/'s29a-tests/compat'
CARD=ORG/'s28-field/card'
NAME='IMG_3177'
ALBUM=Path('DCIM/100CANON')
sys.path[:0]=[str(ROOT/'research/s29/stripes'),str(ROOT/'tools')]
from stripes import SOI,EOI,SOS,COMP,read_tables,table_bytes,need
from check_s21_preview import parse,verify,stream
def sha(data):return hashlib.sha256(data).hexdigest()

def u16be(d,p):return int.from_bytes(d[p:p+2],'big')
def u32(d,p):return int.from_bytes(d[p:p+4],'little')
def put32(d,p,n):struct.pack_into('<I',d,p,n)
def mark(code,payload):
    return bytes((255,code))+struct.pack('>H',len(payload)+2)+payload

def headers(d,wh):
    """Keep the coded scan byte-identical. Group DQT/DHT by table ID."""
    need(d[:2]==SOI and d[-2:]==EOI,'outer markers')
    tables={219:{},196:{}}
    p=2
    tags=[]
    while p<len(d)-4:
        kind=d[p+1]
        n=2+u16be(d,p+2)
        need(d[p]==255 and 4<=n<len(d)-p,'marker bounds')
        body=d[p+4:p+n]
        tags.append((kind,body))
        if kind in tables:
            read_tables(tables[kind],body,kind==196)
        elif kind==192:
            need(body==struct.pack('>BHH',8,wh[1],wh[0])+COMP,'SOF0')
        p+=n
        if kind==218:break
    need([t for t,b in tags]==([225,225] if wh[0]==5184 else [])+[219,219,192,196,196,196,196,218] and
         tags[-1][1]==SOS and set(tables[219])=={0,1} and set(tables[196])=={0,1,16,17},'unexpected tables')
    output=bytearray(SOI)
    seen=set()
    for kind,body in tags:
        if kind in tables:
            if kind in seen:continue
            seen.add(kind)
            body=table_bytes(tables[kind])
        output.extend(mark(kind,body))
    need(len(output)==p-16,'expected 4 fewer markers')
    output.extend(d[p:])
    return bytes(output)

def compact(jpg):
    d=bytearray(jpg)
    # Fixed fields are only for the individually hash-checked 3177 fixture.
    need(d[11126:11134]==bytes.fromhex('0202040001000000') and u32(d,11122)==11148,
         'IFD1 field')
    n=u32(d,11134)
    need(n==9192,'3177 thumbnail length')
    thumb=headers(jpg[11160:11160+n],(160,120))
    put32(d,11134,len(thumb))
    d[11160:11160+n]=thumb+bytes(n-len(thumb))
    return headers(bytes(d),(5184,3456))

def pair(original,jpg):
    spans,_=parse(original)
    old=spans[0][0]
    trailing=spans[2][0]
    preview=stream(jpg)
    result=bytearray(original[:old]+preview)
    result.extend(bytes((-len(result))%4))
    delta=len(result)-trailing
    result.extend(original[trailing:])
    put32(result,122,len(preview))
    for offset in (71682,71818):put32(result,offset,u32(original,offset)+delta)
    raw=bytes(result)
    verify(original,jpg,raw)
    return raw

def inputs():
    out={}
    listings={r['Path']:r for n in ('DCIM','ML') for r in json.loads(
        (ORG/f's29-field/{n}.json').read_text(encoding='utf-8-sig'))}
    for label,folder in [('base',CARD/'ML/FILM/BACKUP/100CANON'),('studio',CARD/ALBUM)]:
        data=[]
        for ext in ('JPG','CR2'):
            path=folder/(NAME+'.'+ext)
            ref=listings[str(path.relative_to(CARD)).replace('/',chr(92))]
            d=path.read_bytes()
            need(sha(d)==ref['SHA256'].lower() and len(d)==ref['Size'],'source hash')
            data.append(d)
        out[label]=tuple(data)
    original=out['base'][1]
    jpg,raw=out['studio']
    need(pair(original,jpg)==raw,'field CR2 oracle')
    test=compact(jpg)
    out['compact']=(test,pair(original,test))
    return out

def prepare(folder):
    manifest={}
    for label,(j,r) in inputs().items():
        full=folder/label/ALBUM
        full.mkdir(parents=True)
        for suffix,data in [('JPG',j),('CR2',r)]:
            f=full/(NAME+'.'+suffix)
            f.write_bytes(data)
            manifest[f'{label}/{f.name}']=dict(sha256=sha(data),bytes=len(data))
    return manifest

if __name__=='__main__':
    for key,(j,r) in inputs().items(): print(key,len(j),sha(j),len(r),sha(r))
