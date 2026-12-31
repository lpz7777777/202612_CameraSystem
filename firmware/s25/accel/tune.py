#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Apply to a clean, temporary S21 IJG tree only. Leave host C as oracle."""
from pathlib import Path
here = Path(__file__).resolve().parent
def patch(name,old,new):
    path=Path(name)
    s=path.read_text()
    if s.count(old)!=1: raise RuntimeError((name, old[:80]))
    path.write_text(s.replace(old,new))

Path("idct25.S").write_text((here/'idct.S').read_text())
# Select ARM only for the normal 8x8, 8-bit IJG 10 ISLOW entry.
p="jidctint.c"
a=Path(p).read_text()
a=a[a.index('GLOBAL(void)\njpeg_idct_islow ('):]
a=a[:a.index('\n}\n')+3]
signature=a[:a.index('{')+1]
patch(p,a,'''#if defined(__arm__) && !defined(__thumb__)
_Static_assert(sizeof(ISLOW_MULT_TYPE)==4 && sizeof(JCOEF)==2 &&
    sizeof(JSAMPLE)==1 && CONST_BITS==13 && PASS1_BITS==2 && PASS2_BITS==5 &&
    DCTSIZE==8 && RANGE_CENTER==512 && RANGE_MASK==1023, "S25 ISLOW layout");
extern void s25_idct(JCOEFPTR,ISLOW_MULT_TYPE *,JSAMPARRAY,JDIMENSION,JSAMPLE *);
'''+signature+'''
  s25_idct(coef_block, (ISLOW_MULT_TYPE *)compptr->dct_table,
           output_buf,output_col,IDCT_range_limit(cinfo));
}
#else
'''+a+'#endif\n')

# Transpose the first pass in-place at store time, then access columns as one
# contiguous 8-word load. Keep that layout until the final quantizer store
# into zigzag order, with no change to the scene quantization tables.
import re
t=lambda i:(i&7)*8+(i>>3)
asm=Path("quant16.S").read_text()
pattern=r"strh r12,\[r2,#(\d+)\]"
indices=list(map(int,re.findall(pattern,asm)))
assert sorted(indices)==list(range(0,128,2))
reordered=iter([indices[t(i)] for i in range(64)])
Path("quant16.S").write_text(re.sub(pattern,lambda m:'strh r12,[r2,#%d]'%next(reordered),asm))
patch("jcdctmgr.c","((DCTELEM) qtbl->quantval[i]) << (compptr->component_needed ? 4 : 3);","""((DCTELEM) qtbl->quantval[
#ifdef __arm__
            (i&7)*8+(i>>3)
#else
            i
#endif
        ]) << (compptr->component_needed ? 4 : 3);""")

fdct=(here/'../../s15/jpeg/fdct.S').read_text()
fdct=fdct.replace('.if \\stride == 4','.if \\bits == 11')
fdct=fdct.replace('    add r3,r0,#256','    add r3,r0,#32')
fdct=fdct.replace('    pass 4,11\n    add r0,r0,#32','    pass 32,11\n    add r0,r0,#4')
fdct=fdct[:fdct.index('    sub r0,r0,#256')]+'''
    sub r0,r0,#32
    add r3,r0,#256
.Lcol:
    ldmia r0,{r4-r11}
    sub ip,r4,r11
    add r4,r4,r11
    sub lr,r5,r10
    add r5,r5,r10
    sub r10,r6,r9
    add r6,r6,r9
    sub r11,r7,r8
    add r7,r7,r8
    mov r8,ip
    mov r9,lr
    pass 4,15
    add r0,r0,#32
    cmp r0,r3
    bne .Lcol
    pop {r4-r11, pc}
.size jpeg_fdct_islow, .-jpeg_fdct_islow
'''
# Odd paths are rarer on high-frequency columns. Their zero detection
# remains, and a single LDM brings all four constants into registers.
constants=re.findall(r'^    ldr r[4-7], =(.+)',fdct,flags=re.M)[-4:]
assert len(constants)==4
block=fdct[fdct.index('    ldr r4, ='):fdct.index('    smlabb ip,r8')]
fdct=fdct.replace(block,'    adr r4,.Lmatrix\n    ldmia r4,{r4-r7}\n\n')
fdct=fdct.replace('jpeg_fdct_islow:\n','.Lmatrix:\n    .word '+','.join(constants)+'\njpeg_fdct_islow:\n')
Path("fdct25.S").write_text(fdct)


# Pack an IDCT hint in unused bytes of the previous discard flag, scoped to
# the current MCU. A short zigzag prefix proves a corner bound. Zero hints
# always run the general kernel. High block indices default to full size.
patch('jpeglib.h','  int s17_discard;', '  unsigned char s17_discard, s25_low;\n  unsigned short s25_mcu;')
patch('jdcoefct.c','      cinfo->s17_discard =','      cinfo->s25_mcu = 0;\n      cinfo->s17_discard =')
patch('jdcoefct.c','\t      (*inverse_DCT) (cinfo, compptr, (JCOEFPTR) (blkp + xindex),',
'''              cinfo->s25_low = ((unsigned)cinfo->s25_mcu >>
                    (2*(blkp + xindex - coef->blk_buffer))) & 3;
\t      (*inverse_DCT) (cinfo, compptr, (JCOEFPTR) (blkp + xindex),''')
patch('jdhuff.c','S15_AC(s, br_state, htbl, return FALSE, label2);',
      'S15_AC(s, br_state, htbl, return FALSE, label2); /* S25 */')
# Only the non-progressive, all-64 case can publish a useful hint.
j=Path('jdhuff.c').read_text().split('/* S25 */',1)[1]
end=j[:j.index('      EndOfBlock: ;')+len('      EndOfBlock: ;')]
patch('jdhuff.c','/* S25 */'+end,end.replace('      EndOfBlock: ;',
'''      EndOfBlock:
        if (coef_limit==64 && k<=10) {
          unsigned mode=k==1 ? 3 : k<=3 ? 2 : 1;
          cinfo->s25_mcu |= mode<<(2*blkn);
        }'''))
patch('jidctint.c','JSAMPARRAY,JDIMENSION,JSAMPLE *);','JSAMPARRAY,JDIMENSION,JSAMPLE *,int);')
patch('jidctint.c','  s25_idct(coef_block,','''  if (cinfo->s25_low>=2) {
    s21_idct2(coef_block, (ISLOW_MULT_TYPE *)compptr->dct_table,
              output_buf,output_col,IDCT_range_limit(cinfo));
    return;
  }
  s25_idct(coef_block,''')
patch('jidctint.c','output_buf,output_col,IDCT_range_limit(cinfo));\n}\n#else',
      'output_buf,output_col,IDCT_range_limit(cinfo),cinfo->s25_low);\n}\n#else')
patch('jidctint.c','''            __builtin_memcpy(row,&v,4);
            __builtin_memcpy(row+4,&v,4);''','''            /* output rows and 8x8 offsets are word aligned by IJG. */
            if ((__UINTPTR_TYPE__)row&3) {
                __builtin_memcpy(row,&v,4);
                __builtin_memcpy(row+4,&v,4);
            } else {
                ((unsigned *)row)[0]=v;
                ((unsigned *)row)[1]=v;
            }''')


# The Simple R/B table contribution is constant. Pre-bias its range-limit
# pointer once per table, replacing per-pixel additions. Retain IJG's G
# accumulation (one right shift after adding both unrounded components).
# Equal width on ARM EABI. The host keeps the original int tables.
p='jdmerge.c'
s=Path(p).read_text()
for field,local,output,ident in [('Cr_r_tab','Crrtab','cred','cr'), ('Cb_b_tab','Cbbtab','cblue','cb')]:
    s=s.replace('int * '+field+';', 'JSAMPLE ** '+field+';')
    s=s.replace('int * '+local+' =','JSAMPLE ** '+local+' =')
    s=s.replace(field+' = (int *)',field+' = (JSAMPLE **)')
    s=s.replace(field+'[i] = (int) DESCALE',field+'[i] = cinfo->sample_range_limit + (int) DESCALE')
    s=s.replace('range_limit[y + '+output+']',output+'[y]')
    s=s.replace('range_limit[y + '+local+'['+ident+']]',''+local+'['+ident+'][y]')
s=s.replace('register int y, cred, cgreen, cblue;', 'register int y, cgreen; JSAMPLE *cred,*cblue;')
assert s.count("JSAMPLE *cred,*cblue;")==2
arm=s[s.index('typedef struct'):s.rindex('#endif /* UPSAMPLE_MERGING_SUPPORTED */')]
orig=Path(p).read_text()
orig=orig[orig.index('typedef struct'):orig.rindex('#endif /* UPSAMPLE_MERGING_SUPPORTED */')]
patch(p,orig,'#ifdef __arm__\n_Static_assert(sizeof(JSAMPLE *)==sizeof(int),"S25 RGB table");\n'+arm+'#else\n'+orig+'#endif\n')

