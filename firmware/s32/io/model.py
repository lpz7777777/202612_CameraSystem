#!/usr/bin/env python3
"""Use S31 logs and existing file sizes to infer counts, without assigning a card speed."""
from pathlib import Path
import struct,json

ROOT=Path(__file__).resolve().parents[3]
LOCAL=ROOT/'private/organization/s31-tests'

def geometry(photo):
    d=LOCAL/f'post{photo}'
    raw=d/f'IMG_{photo}.CR2'
    with raw.open('rb') as f:
        head=f.read(71892)
    start,size,rgb=[struct.unpack_from('<I',head,pos)[0] for pos in (98,122,71682)]
    total=raw.stat().st_size
    jpeg=raw.with_suffix('.JPG').stat().st_size
    skip=jpeg-size+2
    assert (start+size+3)&~3==rgb and 2<=skip<65536-512
    return start,jpeg,skip,total-rgb,total

def counts(layout,offset,verify):
    start,jpg,skip,tail,total=layout
    cap=65536
    groups=written=pages=shifts=pair_count=heap_joins=loan_joins=0
    for part,end in enumerate((start,jpg,tail+offset)):
        off=offset if part==2 else 0
        lead=0
        while off<end:
            n=min(end-off,cap)
            cut=skip-2 if part==1 and not off else 0
            if part and n==cap:
                n-=(written-cut)&511
            ahead=0
            interior=part and not cut and not written&511
            if interior and not off&3 and off&511 and end-off>=cap:
                n=cap-512
                ahead=512-(off&511)
            if lead: n=min(n,cap-512)
            k=min(4-verify,(end-off)//n) if interior and (n==cap or ahead) else 1
            last=ahead if end-off-k*n>=512 else 0
            if not verify:
                shifts+=sum(n+(ahead if i+1<k else last) for i in range(k) if (ahead if i else lead))
                if last and k!=2:shifts+=last
                heap_joins+=k>=2
            loan_joins+=k==4-verify
            off+=k*n
            lead=last
            written+=k*n-cut
            groups+=1
            pair_count+=k//2
            pages+=k
        if part==1:
            padding=bool(written&3)
            written=(written+3)&~3
    assert written==total
    # Include cr_same's 4096 B probe at the unchanged RGB splice.
    return (groups,pages+1,pages+padding,pair_count,shifts,heap_joins,loan_joins)

def main():
    for photo,directory in [(3201,'20261222-210147-300258'),(3202,'20261222-210317-521322')]:
        p=ROOT/'private/studio-link/samples'/directory/'task.json'
        task=json.loads(p.read_text())['task']
        cr=task['cr30']
        assert task['photo']==f'IMG_{photo}.JPG' and task['raw']==1 and task['code']=='E00'
        assert cr['last_pages']==task['batch']==4 and cr['stop_mask']==34 and not cr['trim_mask']
        assert task['chunk']==65536 and task['passio']['aligned']==1
        layout=geometry(photo)
        valid=[]
        for offset in range(0,512,4):
            a=counts(layout,offset,0)
            b=counts(layout,offset,1)
            if (a[0],b[0],a[3],a[4])==(cr['build_runs'],cr['verify_runs'],
                    task['crio']['aligned_pairs'],task['passio']['shifted_bytes']):
                valid.append((a,b))
        print(photo,'compatible sector displacements',len(valid))
        assert valid
        for a,b in sorted(set(valid)):
            print('S31 inferred FIO (build read/write, check read/readback)',a[1],a[2],b[1],b[2])
            for split in (False,True):
                saved=a[6]+(0 if split else a[5])
                print('S32 modeled, split',int(split),a[1]-saved,a[2]-saved,b[1]-b[6],b[2])
        x=task['passio']
        print('S31 logged build read/write ms',x['build_read_us']/1e3,task['crio']['destination_us']/1e3,
              'verify source/candidate ms',x['verify_read_us']/1e3,task['crio']['verify_us']/1e3)

if __name__=='__main__':main()
