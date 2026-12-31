"""Apply to the private build tree only after all S35.1 patches."""
from pathlib import Path
assert __debug__
here=Path(__file__).resolve().parent
def change(name,old,new,n=1):
    p=Path("src")/name
    s=p.read_text()
    assert s.count(old)==n,(name,old)
    p.write_text(s.replace(old,new))

h="s35_storage.h"
change(h,'union s35_storage {', '''struct s36_trace {
    unsigned magic,seq,count,drops,last,change,accept,reject;
    unsigned row[128][2];
};
_Static_assert(sizeof(struct s36_trace)==1056,"bounded trace");
union s35_storage {''')
change(h,'bytes[1536]', 'bytes[1792]')
change(h,'    } report;', '''        struct s36_trace trace;
        unsigned wfirst,wnew,segdim; /* never exported */
    } report;''')
change(h,'==6144','==7168')
w="d5_watch.inc"
change(w,'static inline unsigned d5_clock', (here/'trace.inc').read_text()+'static inline unsigned d5_clock')
anchor='static void __attribute__((target("thumb"),noinline)) s35_grid'
change(w,anchor,(here/'segments.inc').read_text()+anchor)
change(w,'if (mismatch || !d5_clock() ||','if (mismatch || (!dec && trace36.change && s36_changed()) || !d5_clock() ||')
change(w,'&& q->wflags==0x20000001u)', '&& (q->wflags==0x20000001u || q->wflags==0x20000003u))')
change(w,'        st35.active_tick=d5.ticks;', '''        if (!s36_continue(q)) {st35.pending=1;return;}
        st35.active_tick=d5.ticks;''')
change(w,'    ++d5.ticks;', '    ++d5.ticks;\n    unsigned edge=32u; /* clock gated, not idle */')
change(w,'        if (((a|b|c)&4)', '''        if (d5_clock()) edge=(b|c)>3 || e>1 ? 64u : c|(e<<2)|(b<<3);
        if (((a|b|c)&4)''')
change(w,'done: ;','done: s36_edge(edge);')
change(w,'    p35.seq=seq;', '''    memset(&trace36,0,sizeof(trace36));
    trace36.magic=0x36334a53u;trace36.seq=seq;
    st35.wfirst=st35.wnew=st35.segdim=0;
    p35.seq=seq;''')
change('rs_console.inc','int ok=id==P35_ITEM ?', '''int ok=id==S36_ITEM ? s36_read(buf,off,n,rs_seq,token) :
           id==P35_ITEM ?''')
# Preserve the original predicates, evaluation order and short circuit, including 
# the post-publish grace interval. Return one reason, never a fabricated mask.
f='studio_link.inc'
change(f,'S35.1','S36',2)
code=(Path('src')/f).read_text()
old=code[code.index('static int sl_busy(void)'):code.index('/* Status is the only request')]
terms=old.split('return ')[1].split(';')[0].split(' ||')
assert len(terms)==18
new='static int __attribute__((target("thumb"))) sl_why(void)\n{\n'
for k,t in enumerate(terms,1):
    new+=f'    if ({t.strip()}) return {k};\n'
new+='    return 0;\n}\nstatic int sl_busy(void) {return !!sl_why();}\n\n'
change(f,old,new)
change(f,'    sei(key);\n    return snprintf(buf,SL_JSON,','    sei(key);\n    int why=sl_why();\n    return snprintf(buf,SL_JSON,')
change(f,r'\"busy\":%d,',r'\"busy\":%d,\"why\":%d,')
change(f,'sl_busy(),sl_received()', '!!why,why,sl_received()')
