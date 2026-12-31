#!/usr/bin/env python3
"""Merge same-allocation CR2 file operations in a fresh, S31-patched source tree."""
from hashlib import sha256
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE='48c0e6e9e385d822d2a7f323a7877ac9db33a6fd1d11542745962bef7a278743'
def patch(s):
    if sha256(s.encode()).hexdigest()!=BASE:
        raise ValueError('Unexpected S31 stream.inc')
    def edit(old,new):
        nonlocal s
        if s.count(old)!=1: raise ValueError('Unexpected marker '+old)
        s=s.replace(old,new)
    edit('/* Three ranges in file order:', '#include "s32_pairs.inc"\n\n/* Three ranges in file order:')
    edit('static int cr_copy(struct cr_job *c,int verify)', '''#if defined(__arm__) && defined(CONFIG_700D_115)
static __attribute__((target("thumb"))) int cr_copy(struct cr_job *c,int verify)
#else
static int cr_copy(struct cr_job *c,int verify)
#endif''')
    edit('''            for (unsigned i=0;i<count;i++)
            {
                unsigned char *page=cr_page(c,i,verify);
                unsigned in=i?ahead:lead,outside=i+1==count?last:ahead;
                unsigned got=n-in+outside;
                if (n<=in || got>c->cap || !cr_read_page(src,page,got,verify)) goto done;''',
'''            /* A joined displaced span uses 2*(cap-512) body bytes.
             * Its end plus at most 508 lookahead bytes remains below
             * B's saved sector even while the old carry is still live. */
            unsigned map=part==1 && written==c->start ? 0 : cr_pair_map(c,count,verify);
            for (unsigned i=0,span;i<count;i+=span)
            {
                span=1u+((map>>i)&1u);
                unsigned char *page=cr_page(c,i,verify);
                unsigned in=i?ahead:lead,outside=i+span==count?last:ahead;
                unsigned got=span*n-in+outside;
                if (n<=in || got>span*c->cap || !cr_read_page(src,page,got,verify)) goto done;''')
    edit('if (!verify) tail=page+body;', 'if (!verify) tail=page+span*n;')
    edit('''            for (unsigned i=0;i<count;i++)
            {
                if (i)''','''            for (unsigned i=0,span;i<count;i+=span)
            {
                span=verify ? 1u:1u+((map>>i)&1u);
                if (i)''')
    edit('''                unsigned char *a=cr_page(c,i,verify);
                if (!off && cr_hash(a)!=sig) {result=CR_CHANGED;goto done;}
                unsigned emit=n;''',
'''                unsigned char *a=cr_page(c,i,verify);
                /* A joined verify read always begins at logical index
                 * >=1, hence its inner boundary is n, not cap. No FIO
                 * sees the interior pointer. Compare B one page at a time. */
                if (verify && map && i==c->loan) a=c->page[c->loan]+n;
                if (!off && cr_hash(a)!=sig) {result=CR_CHANGED;goto done;}
                unsigned emit=span*n;''')
    edit('emit=n-skip;', 'emit=span*n-skip;')
    edit('''                lead=i+1==count?last:ahead;
                off+=n;written+=emit;''','''                lead=i+span==count?last:ahead;
                off+=span*n;written+=emit;''')
    edit('if (!verify && (i&1)) ++lab_diag.cr_pairs;',
         'if (!verify && (span==2 || (i&1))) ++lab_diag.cr_pairs;')
    return s

def apply(tree):
    src=tree/'src'
    if not (tree/'platform/700D.115/internals.h').is_file() or not (src/'s31_extra.inc').is_file():
        raise ValueError('Expected a 700D.115 S31 tree')
    stream=src/'stream.inc'
    result=patch(stream.read_text())
    (src/'s32_pairs.inc').write_text((HERE/'pairs.inc').read_text())
    stream.write_text(result)

if __name__=='__main__':
    apply(Path.cwd())
