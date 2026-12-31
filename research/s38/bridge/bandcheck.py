# SPDX-License-Identifier: GPL-2.0-or-later
"""Consume each borrowed, strided CPU view before returning its token."""
import struct
S,V,B=0x125000,0x124000,0x130000
R=0x100000
SZ=408
LINE=10368
CAP=8*LINE
REJECT=0xffffffff
GUARD=b'\x45'*64
class Bands:
    def __init__(self,branch,epoch,negatives=False):
        self.m=m=branch.vm
        self.call=c=branch.call
        self.epoch=epoch
        self.rows=0
        self.views=0
        self.negatives=negatives
        for p,n in ((S,SZ),(V,24),(B,CAP)):
            m.mem_write(p,bytes(n))
            for k in (p-len(GUARD),p+n):
                m.mem_write(k,GUARD)
                branch.guards.append((k,GUARD))
        self.args=(S,0x400000,B,CAP,epoch)
        if negatives:
            for band,cap,token in [(B,CAP-1,epoch),(B+1,CAP,epoch),(B,CAP,0)]:
                assert c('s38_open',S,0x400000,band,cap,token)==REJECT
            assert not any(m.mem_read(S,SZ))
        assert c('s38_open',*self.args)==0
        if negatives:
            assert c('s38_push',S,R,LINE-1)==REJECT
            assert c('s38_push',S,0,0)==REJECT
            assert c('s38_take',S,V)==REJECT
    def next(self,branch,row,alias=False):
        m,c=self.m,self.call
        if row:m.mem_write(R,row)
        ret=c('s38_push',S,R if row else 0,len(row))
        branch.calls+=1
        if row:assert m.mem_read(R,len(row))==row
        branch.check()
        if ret==0:return b''
        assert ret==(2 if self.rows%8==7 else 1)
        line=bytes(m.mem_read(B+LINE*(self.rows%8),LINE))
        self.rows+=1
        return line
    def consume(self,sink,quarantine=False):
        m,c=self.m,self.call
        assert self.rows and self.rows%8==0 and self.views==3*(self.rows//8-1)
        # Independently reconstruct the 8-row band from three CPU views.
        assembled=bytearray(CAP)
        for i in range(3):
            assert c('s38_take',S,V)==0
            self.views+=1
            ptr,epoch,seq,pitch,x,y=struct.unpack('<6I',m.mem_read(V,24))
            assert (ptr,epoch,seq,pitch,x,y)==(B+i*3456,self.epoch,self.views,LINE,i*1728,self.rows-8)
            for r in range(8):
                pos=LINE*r+2*x
                assembled[pos:pos+3456]=m.mem_read(ptr+pitch*r,3456)
            if self.negatives:
                before=bytes(m.mem_read(S,SZ))
                assert c('s38_take',S,V)==REJECT
                assert c('s38_push',S,R,LINE)==REJECT
                assert c('s38_finish',S,epoch,seq-1,1)==REJECT
                assert c('s38_finish',S,epoch+1,seq,1)==REJECT
                assert m.mem_read(S,SZ)==before
            if quarantine and i==1:
                assert c('s38_finish',S,epoch,seq,0)==5
                before=bytes(m.mem_read(B,CAP))
                assert c('s38_finish',S,epoch,seq,1)==REJECT
                assert c('s38_push',S,R,LINE)==REJECT
                assert c('s38_take',S,V)==REJECT
                assert c('s38_open',*self.args)==REJECT
                assert m.mem_read(B,CAP)==before
                return
            expected=2 if i<2 else 4 if self.rows==3456 else 1
            assert c('s38_finish',S,epoch,seq,1)==expected
            if self.negatives:assert c('s38_finish',S,epoch,seq,1)==REJECT
        assert m.mem_read(B,CAP)==assembled
        sink.write(assembled)
