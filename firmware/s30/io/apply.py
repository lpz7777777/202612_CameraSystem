#!/usr/bin/env python3
"""Apply Studio S30 CR2 changes inside a fresh temporary 700D.115 build tree."""
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]/'s28/src/storage'


def replace(src,old,new):
    if src.count(old)!=1:
        raise ValueError('S30 CR2 anchor mismatch: '+old)
    return src.replace(old,new)


def sources():
    cr=(BASE/'cr2_preview.inc').read_text()
    stream=(BASE/'stream.inc').read_text()
    # Preserve 64 KiB whenever it works, then try a smaller pair before
    # taking the full drop to 32 KiB. Keep manual and recovery reads intact.
    cr=replace(cr,'    for (c->cap=limit;c->cap>=8192u;c->cap/=2)', '''    unsigned next;
    for (c->cap=limit;c->cap>=8192u;c->cap=next)''')
    cr=replace(cr,'        unsigned n=c->cap;\n#ifdef S28_CR_TRACE', '''        unsigned n=c->cap;
        next=n/2;
#ifdef S28_CR_TRACE
        if (!studio_lab_io && c->shot->restart!=4 && n==65536u) next=57344u;
        if (n==57344u) next=32768u;''')
    start=cr.index('/* Keep extra headroom')
    end=cr.index('#include "stream.inc"',start)
    cr=cr[:start]+(HERE/'paging.inc').read_text()+'\n'+cr[end:]
    cr=replace(cr,'        if (phase==3) cr_trim(&c);','''        if (phase==3)
        {
#ifdef S28_CR_TRACE
            lab_diag.cr_pages=c.pages;
#endif
            cr_trim(&c);
        }''')
    cr=replace(cr,'    studio_rt_trace(ST_EV_CARD,result,c.cap);','''#ifdef S28_CR_TRACE
    if (!lab_diag.cr_pages) lab_diag.cr_pages=c.pages;
#endif
    studio_rt_trace(ST_EV_CARD,result,c.cap);''')
    if stream.count('cr_trim(c);')!=4:
        raise ValueError('S30 CR2 trim count')
    stream=replace(stream,'>=50u*count))) cr_trim(c);','>=50u*count))) cr_reduce(c,2);')
    stream=stream.replace('cr_trim(c);','cr_reduce(c,1);')
    anchor='        if (!lab_pause(c->shot->token,0) || !cr_running(c)) return 0;'
    stream=replace(stream,anchor,anchor+'''
#ifdef S28_CR_TRACE
        /* Once after an interactive pause. No DCIM handle is held yet.
         * A slow-card reduction is permanent until the next photo. */
        if (lab_diag.cr_trimmed==1 && lab_diag.cr_batch>2 &&
            c->total-pos>=8u*c->cap)
        {
            lab_diag.cr_trimmed|=4;
            cr_fill(c,0);
        }
#endif''')
    anchor='            unsigned batch_at=count>2 ? get_ms_clock():0;'
    stream=replace(stream,anchor,'''#ifdef S28_CR_TRACE
            if (verify) ++lab_diag.cr_verify_runs;
            else ++lab_diag.cr_build_runs;
#endif
'''+anchor)
    # Keep the complete source hash computed before moving any bytes.
    # An APP tail with 2+ expendable bytes admits the SOI in the same FIO
    # operation. Otherwise keep the original split write at the boundary.
    anchor='''                    emit=n-skip;
                    if (skip && emit)
                        for (unsigned k=0;k<emit;k++) a[k]=a[skip+k];
                    if (emit && written==c->start)'''
    stream=replace(stream,anchor,'''                    emit=n-skip;
                    int prefix=emit && skip>=2 && written==c->start;
                    if (skip && emit)
                    {
                        if (prefix) { skip-=2; emit+=2; }
                        for (unsigned k=0;k<emit;k++) a[k]=a[skip+k];
                    }
                    if (prefix) { a[0]=255; a[1]=216; }
                    else if (emit && written==c->start)''')
    return {'cr2_preview.inc':cr,'stream.inc':stream}


def apply(tree):
    src=tree/'src'
    if not (tree/'platform/700D.115').is_dir() or not (src/'studio_link.inc').is_file():
        raise ValueError('Expected an unpacked 700D.115 Studio Link source tree')
    updated=sources()
    for name,value in updated.items():
        if (src/name).read_text() not in ((BASE/name).read_text(),value):
            raise ValueError('Refusing to replace modified '+name)
    for name,value in updated.items():
        (src/name).write_text(value)


if __name__=='__main__':
    apply(Path.cwd())
