"""Follow S36, with the 700D.115 encoder and decoder sharing a warm JP table."""
from pathlib import Path
assert __debug__
def edit(name,before,after,n=1):
    p=Path('src')/name
    s=p.read_text()
    assert s.count(before)==n,(name,before)
    p.write_text(s.replace(before,after))
edit('studio_link.inc','\\"build\\":\\"S36\\"','\\"build\\":\\"S36.1\\"',2)
edit('s35_storage.h','    unsigned row[128][2];','''    unsigned row[128][2];
    unsigned changes,overflow;
    unsigned counters[7][2];''')
edit('s35_storage.h','wfirst,wnew,segdim;', 'wfirst,wnew,segdim,previous_length;')
edit('s35_storage.h','==1056','==1120')
w='d5_watch.inc'
edit(w,'    if (a==0xff4241fcu && !b && !c && end==0xff4241acu) state|=1u<<7;', '''    /* Encoder registration writes the outside pair only. Never assume
     * the other pair is zero after decoder unregistration. */
    unsigned warm=b==0xff2c3018u && c==0xff2c301cu;
    if (warm) state|=1u<<29;
    if (a==0xff4241fcu && end==0xff4241acu) {
        if ((!b && !c) || warm) state|=1u<<7;
        else state|=1u<<30;
    }
    /* A retained software count copied at JP completion, not a W22
     * capacity or a promise that bytes have reached the card. */
    unsigned len=RAM36(0x39a8c+56);
    if (len!=st35.previous_length) {
        st35.previous_length=len;
        if (len && len<0x04000000u) {
            unsigned i=trace36.changes;
            if (i<7) {
                trace36.counters[i][0]=d5.ticks;
                trace36.counters[i][1]=len;
                trace36.changes=i+1;
            } else ++trace36.overflow;
        }
    }''')
edit(w,'    st35.wfirst=st35.wnew=st35.segdim=0;', '''    st35.wfirst=st35.wnew=st35.segdim=0;
    st35.previous_length=RAM36(0x39a8c+56);''')
