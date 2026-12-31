#!/usr/bin/env python3
"""S37 CR2 staging: fixed-stride sectors, checked pair ownership, per-pass I/O."""
from pathlib import Path
from hashlib import sha256
import sys

BASE={
    'stream.inc':'b39dd3c393d40b5327690cf95d14188f07d1cbe24bb7465e7756d27cbb976ad8',
    'cr2_preview.inc':'62aeb059e38d6dea4706648551f0967bbb387060d9a9824b1769f9155e135eed',
    's32_pairs.inc':'44ac828dc1f6c34693467cf2dcf38ca4daa9ab912f5aae36fd4085af75c92e87',
}
def patch(files):
    d=files.copy()
    def edit(key,src,dst):
        if d[key].count(src)!=1:raise ValueError(key+' marker: '+src)
        d[key]=d[key].replace(src,dst)
    def job(a,b):edit('cr2_preview.inc',a,b)
    def stream(a,b):edit('stream.inc',a,b)
    job('unsigned pages,loan;','''unsigned pages,loan,joined;
    unsigned char *carry;''')
    job('while (c->pages>2) free(c->page[--c->pages]);','''while (c->pages>2)
    {
        unsigned i=--c->pages;
        if (!(c->joined & (1u<<(i-1u)))) free(c->page[i]);
        c->page[i]=0;
    }
    c->joined=0;''')
    job('if (c->split) free(c->b);','''if (c->carry) free(c->carry);
    if (c->split) free(c->b);''')
    job('    cr_fill(c,1);','''    /* Two independent sector slots. A denied allocation keeps S32.
     * Only the worker owns this memory; it survives trimming the optional
     * read-ahead pages but is never required for restart verification. */
    if (studio_lab_align && !studio_lab_io && c->shot->restart!=4 &&
        c->cap==65536u && heap>1536*1024+8192 && region>4096 &&
        cr_running(c) && !job_user_pause && rt_can_develop(0))
        c->carry=studio_rt_alloc(ST_RT_LAB,1024u,MEM_DMA|MEM_LAB_PIN);
    cr_fill(c,1);''')
    job('        unsigned char *page=studio_rt_alloc(ST_RT_LAB,n,MEM_DMA|MEM_LAB_PIN);','''        /* Only merge pages that explicitly share ownership. Split into
         * singles on fragmentation. Preserve both original heap margins. */
        if (c->carry && c->pages+2<=CR_PAGES && heap>floor+(int)(2*n)+2048 &&
            region>(int)(2*n)+2048)
        {
            unsigned char *p=studio_rt_alloc(ST_RT_LAB,2*n,MEM_DMA|MEM_LAB_PIN);
            if (p)
            {
                c->joined|=1u<<c->pages;
                c->page[c->pages++]=p;
                c->page[c->pages++]=p+n;
                continue;
            }
        }
        unsigned char *page=studio_rt_alloc(ST_RT_LAB,n,MEM_DMA|MEM_LAB_PIN);''')
    edit('s32_pairs.inc','    if (map) lab_diag.cr_stop|=64u;', '''    /* B is skipped for source readback, and the batch may end
     * halfway through a pair. Never include that final singleton. */
    map|=(c->joined>>verify)&((1u<<(count-1u))-1u);
    if (map) lab_diag.cr_stop|=64u;''')
    stream('    lab_diag.cr_src_us+=duration;', '''#ifdef S37_CR_METRICS
    ++lab_diag.io37[verify?2:0];
    if (duration>=20000u) ++lab_diag.io37[verify?7:5];
    if (!verify && duration>lab_diag.io37[8]) lab_diag.io37[8]=duration;
#endif
    lab_diag.cr_src_us+=duration;''')
    stream('    if (verify) lab_diag.cr_check_us+=duration;', '''#ifdef S37_CR_METRICS
    ++lab_diag.io37[verify?3:1];
    if (duration>=20000u) ++lab_diag.io37[verify?7:6];
    if (!verify && duration>lab_diag.io37[9]) lab_diag.io37[9]=duration;
#endif
    if (verify) lab_diag.cr_check_us+=duration;''')
    stream('            /* Batch only uniform interior pages.', '''            /* Finish the splice at a 64 KiB file offset. External
             * carry slots then permit full 64 KiB pages even for a
             * displaced source. Short tails and awkward JPEG headers
             * keep the original bounded sector path. On a restart in
             * the middle of a strip, prime the carry with a half page. */
            if (c->carry && align && part && end-off>=c->cap && !(off&3u))
            {
                unsigned prefix=part==1 && written==c->start;
                unsigned skip=prefix && off<c->skip ? c->skip-off:0;
                unsigned dest=written+(prefix ? 2u-skip:0u);
                unsigned take=c->cap-(dest & (c->cap-1u));
                unsigned pad=(0u-off-take)&511u;
                if (take+pad>c->cap+lead) take-=32768u;
                if (!(dest&3u) && take>lead && (off || take>=4096u) &&
                    (!prefix || (skip>=2 && take>skip)))
                {
                    n=take;
                    ahead=pad;
                }
            }
            /* Batch only uniform interior pages.''')
    stream('                count=MIN(available,(end-off)/n);','''                if (!c->carry || n==c->cap) count=MIN(available,(end-off)/n);''')
    stream('            unsigned char *tail=saved;', '''            if (c->carry) saved=c->carry;
            unsigned char *tail=saved;''')
    stream('                if (!verify && in)\n', '''                if (!verify && c->carry)
                {
                    /* Preserve the NEXT tail before moving this page.
                     * Never move or DMA beyond the owned span. */
                    unsigned char *next=tail==saved?saved+CR_SECTOR:saved;
                    if (outside) memcpy(next,page+got-outside,outside);
                    if (in)
                    {
                        cr_slide(page,got-outside,in);
                        memcpy(page,tail,in);
                    }
#ifdef S28_CR_TRACE
                    lab_diag.cr_shift_bytes+=outside+(in?span*n:0);
#endif
                    tail=next;
                }
                else if (!verify && in)
''')
    stream('if (!verify) tail=page+span*n;', 'if (!verify && !c->carry) tail=page+span*n;')
    stream('if (verify && map && i==c->loan) a=c->page[c->loan]+n;',
           'if (verify && i && (map & (1u<<(i-1u)))) a=cr_page(c,i-1u,1)+n;')
    stream('                if (!cr_emit(c,out,emit,verify,a,tail,lead)) goto done;', '''#ifdef S37_CR_METRICS
                if (!verify && emit && !((written|emit)&65535u)) ++lab_diag.io37[4];
#endif
                if (!cr_emit(c,out,emit,verify,a,tail,lead)) goto done;''')
    stream('Carry survives only inside the mandatory pair.', 'Carry survives in its sector slot or the mandatory pair.')
    return d

def apply(tree):
    src=Path(tree)/'src'
    if not (src/'s31_extra.inc').exists() or not (Path(tree)/'platform/700D.115/internals.h').exists():
        raise ValueError('Expected S36.1 700D.115')
    files={k:(src/k).read_text() for k in [*BASE,'lab_errors.inc','rt_log.inc']}
    for k,hash_ in BASE.items():
        if sha256(files[k].encode()).hexdigest()!=hash_:raise ValueError('Unexpected S36.1 '+k)
    d=patch(files)
    for k,a,b in [
        ('lab_errors.inc','} lab_diag;','    unsigned io37[10];\n} lab_diag;\n#define S37_CR_METRICS 1'),
        ('rt_log.inc','pos+1016','pos+1140'),
        ('rt_log.inc','        " latency=', '        " cr37='+'/'.join(['%d']*10)+'"\n        " latency='),
        ('rt_log.inc','        nd,dial,nh,half,','        '+','.join('lab_diag.io37[%d]'%i for i in range(10))+',\n        nd,dial,nh,half,')]:
        if d[k].count(a)!=1:raise ValueError('Unexpected '+k+' '+a)
        d[k]=d[k].replace(a,b)
    for k,v in d.items():(src/k).write_text(v)

if __name__=='__main__':
    apply(Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd())
