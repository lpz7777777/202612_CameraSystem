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

Path("idct26.S").write_text((here/'idct.S').read_text())
# Select ARM only for the normal 8x8, 8-bit IJG 10 ISLOW entry.
p="jidctint.c"
a=Path(p).read_text()
a=a[a.index('GLOBAL(void)\njpeg_idct_islow ('):]
a=a[:a.index('\n}\n')+3]
signature=a[:a.index('{')+1]
patch(p,a,'''#if defined(__arm__) && !defined(__thumb__)
_Static_assert(sizeof(ISLOW_MULT_TYPE)==4 && sizeof(JCOEF)==2 &&
    sizeof(JSAMPLE)==1 && CONST_BITS==13 && PASS1_BITS==2 && PASS2_BITS==5 &&
    DCTSIZE==8 && RANGE_CENTER==512 && RANGE_MASK==1023, "S28 ISLOW layout");
extern void s28_idct(JCOEFPTR,ISLOW_MULT_TYPE *,JSAMPARRAY,JDIMENSION,JSAMPLE *);
'''+signature+'''
  s28_idct(coef_block, (ISLOW_MULT_TYPE *)compptr->dct_table,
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



# Pack an IDCT hint in unused bytes of the previous discard flag, scoped to
# the current MCU. A short zigzag prefix proves a corner bound. Zero hints
# always run the general kernel. High block indices default to full size.
patch('jpeglib.h','  int s17_discard;', '  unsigned char s17_discard, s28_low;\n  unsigned short s28_mcu;')
patch('jdcoefct.c','      cinfo->s17_discard =','      cinfo->s28_mcu = 0;\n      cinfo->s17_discard =')
patch('jdcoefct.c','\t      (*inverse_DCT) (cinfo, compptr, (JCOEFPTR) (blkp + xindex),',
'''              cinfo->s28_low = ((unsigned)cinfo->s28_mcu >>
                    (2*(blkp + xindex - coef->blk_buffer))) & 3;
\t      (*inverse_DCT) (cinfo, compptr, (JCOEFPTR) (blkp + xindex),''')
patch('jdhuff.c','S15_AC(s, br_state, htbl, return FALSE, label2);',
      'S15_AC(s, br_state, htbl, return FALSE, label2); /* S28 */')
# Only the non-progressive, all-64 case can publish a useful hint.
j=Path('jdhuff.c').read_text().split('/* S28 */',1)[1]
end=j[:j.index('      EndOfBlock: ;')+len('      EndOfBlock: ;')]
patch('jdhuff.c','/* S28 */'+end,end.replace('      EndOfBlock: ;',
'''      EndOfBlock:
        if (coef_limit==64 && k<=10) {
          unsigned mode=k==1 ? 3 : k<=3 ? 2 : 1;
          cinfo->s28_mcu |= mode<<(2*blkn);
        }'''))
patch('jidctint.c','JSAMPARRAY,JDIMENSION,JSAMPLE *);','JSAMPARRAY,JDIMENSION,JSAMPLE *,int);')
patch('jidctint.c','  s28_idct(coef_block,','''  if (cinfo->s28_low>=2) {
    s21_idct2(coef_block, (ISLOW_MULT_TYPE *)compptr->dct_table,
              output_buf,output_col,IDCT_range_limit(cinfo));
    return;
  }
  s28_idct(coef_block,''')
patch('jidctint.c','output_buf,output_col,IDCT_range_limit(cinfo));\n}\n#else',
      'output_buf,output_col,IDCT_range_limit(cinfo),cinfo->s28_low);\n}\n#else')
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
patch(p,orig,'#ifdef __arm__\n_Static_assert(sizeof(JSAMPLE *)==sizeof(int),"S28 RGB table");\n'+arm+'#else\n'+orig+'#endif\n')


# S28. This temporary build has one integer forward transform, ISLOW 8x8.
from fuse import generate
generate(fdct,[indices[t(i)] for i in range(64)],constants)
j='jcdctmgr.c'
src=Path(j).read_text()
i=src.index('    /* Perform the DCT */')
stop=src.index('\n  }\n}\n',i)
patch(j,src[i:stop],'''#ifdef __arm__
    _Static_assert(sizeof(DCTELEM)==4 && sizeof(JCOEF)==2 && DCTSIZE==8, "8x8");
    extern void s28_fused(JSAMPARRAY,JDIMENSION,DCTELEM *,JCOEFPTR);
    s28_fused(sample_data,start_col,divisors,coef_blocks[bi]);
#else
'''+src[i:stop]+'''
#endif''')
src=Path(j).read_text()
assert src.count('fdct->do_dct[ci] = jpeg_fdct_islow;')==2
Path(j).write_text(src.replace('fdct->do_dct[ci] = jpeg_fdct_islow;','''#ifdef __arm__
    fdct->do_dct[ci] = NULL; /* s28_fused is called directly */
#else
    fdct->do_dct[ci] = jpeg_fdct_islow;
#endif'''))

# Use the existing table order, verified before handing its address to ARM.
Path('unpack26.S').write_bytes((here/'unpack.S').read_bytes())
p='jdmerge.c'
src=Path(p).read_text()
i=src.index('  /* Loop for each pair of output pixels */',src.index('\nh2v1_merged_upsample ('))
stop=src.index('\n}',i)
patch(p,src[i:stop],'''  if (width && !(width&7)) {
    _Static_assert(sizeof(JSAMPLE)==1 && RGB_PIXELSIZE==3 && RGB_RED==0 &&
      RGB_GREEN==1 && RGB_BLUE==2 && SCALEBITS==16, "RGB grid");
    _Static_assert(__builtin_offsetof(my_upsampler,Cb_b_tab)==__builtin_offsetof(my_upsampler,Cr_r_tab)+4 &&
      __builtin_offsetof(my_upsampler,Cr_g_tab)==__builtin_offsetof(my_upsampler,Cr_r_tab)+8 &&
      __builtin_offsetof(my_upsampler,Cb_g_tab)==__builtin_offsetof(my_upsampler,Cr_r_tab)+12, "table order");
    extern void s28_unpack(JSAMPROW,JSAMPROW,JSAMPROW,JSAMPROW,void *,JSAMPLE *,JSAMPROW);
    s28_unpack(inptr0,inptr1,inptr2,outptr,&upsample->Cr_r_tab,range_limit,inptr0+width);
    return;
  }
'''+src[i:stop])

# Store (pending_bits-8) in r5. Each add sets N directly and each byte
# consumed reestablishes it. Committed state retains IJG's 0..7 count.
# A zero AC can also skip the bottom-of-loop branch for nonzero ACs.
import json
pack_source=(here/'../../s21/accel/pack.S').read_text()
fast=pack_source.replace('    cmp r5,#8\n    blo 2f\n1:\n    sub r5,r5,#8',
                         '    bmi 2f\n1:').replace('    cmp r5,#8\n    bhs 1b',
                         '    subs r5,r5,#8\n    bpl 1b')
fast=fast.replace('    add r5,r5,ip','    adds r5,r5,ip')
fast=fast.replace('    mov r0,#0\n    mov lr,r11',
                  '    mov r0,#0\n    sub r5,r5,#8\n    mov lr,r11')
fast=fast.replace('    rsb r2,r5,#24','    add r5,r5,#8\n    rsb r2,r5,#24')
fast=fast.replace('    addeq r9,r9,#16\n    beq .Ls21next','    beq .Ls28zero')
fast=fast.replace('.Ls21general:\n','''.Ls28zero:
    add r9,r9,#16
    cmp r1,r8
    blo .Ls21ac
    b .Ls21eob
.Ls21general:
''')
assert fast.count('adds r5,r5,ip')==4 and fast.count('cmp r5,#8')==0
fmt=lambda s:'\n'.join(json.dumps(k) for k in s.splitlines(keepends=True))
patch('jchuff.c',fmt(pack_source),fmt(fast))

# Supported encoder always has exactly three components. Use space formerly
# reserved for ten indirect transform pointers, without growing the arena.
j='jcdctmgr.c'
patch(j,'  forward_DCT_method_ptr do_dct[MAX_COMPONENTS];',
'''#ifdef __arm__
  union {
    forward_DCT_method_ptr do_dct[MAX_COMPONENTS];
    unsigned short prune[3][6];
  };
#else
  forward_DCT_method_ptr do_dct[MAX_COMPONENTS];
#endif''')
patch(j,'  forward_DCT_method_ptr do_dct = fdct->do_dct[compptr->component_index];',
'''#ifndef __arm__
  forward_DCT_method_ptr do_dct = fdct->do_dct[compptr->component_index];
#else
  _Static_assert(sizeof(fdct->prune)<=sizeof(fdct->do_dct),"ISLOW thresholds");
#endif''')
src=Path(j).read_text()
assert src.count('fdct->do_dct[ci] = NULL;')==2
Path(j).write_text(src.replace('fdct->do_dct[ci] = NULL;',''))
patch(j,'    extern void s28_fused(JSAMPARRAY,JDIMENSION,DCTELEM *,JCOEFPTR);',
      '    extern void s28_fused(JSAMPARRAY,JDIMENSION,DCTELEM *,JCOEFPTR,const unsigned short *);')
patch(j,'    s28_fused(sample_data,start_col,divisors,coef_blocks[bi]);',
      '    s28_fused(sample_data,start_col,divisors,coef_blocks[bi],fdct->prune[compptr->component_index]);')
tag='        dtbl[i] = (DCTELEM)(0xffffffffu/(unsigned)dtbl[i]+2);'
patch(j,tag+'\n      }',tag+'\n      }\n'+(here/'threshold.inc').read_text())

# AC table entries expose the complete 16-bit store value, the code
# length, the symbol, and the combined length. The latter is nonzero
# only when this prefix identifies both a code and all amplitude bits.
p='jdhuff.c'
src=Path(p).read_text()
src=src.replace('l | (sym<<8) | (coeff*16777216) | ((l+n)<<16)',
'''(l<<16) | (sym<<20) | (unsigned short)coeff |
         (coeff ? (unsigned)(l+n)<<28 : 0u)''')
src=src.replace('nb & 15','(nb>>16) & 15').replace('(nb>>8)&255','(nb>>20)&255')
src=src.replace('__builtin_expect(nb>>24, 1)','__builtin_expect((unsigned)nb>>28, 1)')
src=src.replace('bits_left -= (nb >> 16)&255;', 'bits_left -= (unsigned)nb >> 28;')
src=src.replace('k += (nb>>12)&15;', 'k += (nb>>24)&15;')
src=src.replace('(*block)[jpeg_natural_order[k]] = (JCOEF)(nb>>24);',
               '(*block)[jpeg_natural_order[k]] = (JCOEF)nb;')
assert src.count('nb>>20')==2 and src.count('(unsigned)nb>>28')==1
assert 'coeff ? (unsigned)(l+n)<<28' in src
Path(p).write_text(src)

# The IJG 4:2:2 prep gate guarantees a multiple of 16 pixels.
# Put the luma rounding bias directly in an ARM halfword MAC.
# One end-pointer test per 8 pixels replaces two decrement branches.
convert=(here/'../../s15/jpeg/convert.S').read_text()
convert=convert.replace('    ldr r4,[sp,#36]', '''    ldr r4,[sp,#36]
    add r4,r4,r4,lsl #1
    add r4,r0,r4
    push {r4}
    mov r4,#32768''')
convert=convert.replace('    smulbb lr,r5,r8','    smlabb lr,r5,r8,r4')
convert=convert.replace('    add lr,lr,#32768\n','')
convert=convert.replace('    subs r4,r4,#4\n    bne 1b','''    pair 0
    pair 1
    ldr lr,[sp]
    cmp r0,lr
    bne 1b
    add sp,sp,#4''')
Path('convert27.S').write_text(convert)

# r0 is always 0x01000000 on the fast path. Its low byte remains zero
# for FF stuffing. CMN compares the low byte alone, without masking.
pack27=fast.replace('    mov r0,#0\n    sub r5,r5,#8',
                    '    mov r0,#0x01000000\n    sub r5,r5,#8')
pack27=pack27.replace('    and ip,ip,#255\n','').replace('    cmp ip,#255','    cmn r0,ip,lsl #24')
# Determine the exact final halfword while its four pairs are resident.
# If the only nonzero halfword is DC, go straight to the EOB.
pack27=pack27[:pack27.index('.Ls21last:')]+'''.Ls21last:
    ldmdb r8!,{r2,r3,ip,lr}
    orr r10,ip,lr
    orr r11,r2,r3
    orrs r11,r10,r11
    bne .Ls21found
    cmp r8,r1
    bhi .Ls21last
    b .Ls21eob
.Ls21found:
    cmp r10,#0
    beq .Ls28low
    cmp lr,#0
    moveq lr,ip
    addne r8,r8,#16
    addeq r8,r8,#12
    b .Ls28end
.Ls28low:
    cmp r3,#0
    moveq lr,r2
    movne lr,r3
    addne r8,r8,#8
    addeq r8,r8,#4
.Ls28end:
    movs lr,lr,lsr #16
    subeq r8,r8,#2
    add r1,r1,#2
    cmp r1,r8
    bhs .Ls21eob
    mov r2,r9
    mov r9,#0
    mov r3,r7
'''+pack27[pack27.index('.Ls21ac:'):]
pack27=pack27.replace('    cmpeq r9,#0\n','')
patch('jchuff.c',fmt(fast),fmt(pack27))

# Accumulate the 8x8 AC stream in column order for the ARM ISLOW kernel.
# Reduced-IDCT thumbnail paths still use a natural-order coefficient block.
order=[indices.index(i*2) for i in range(64)]+[63]*16
offsets=['{'+','.join(str(2*f(i)) for i in order)+'}' for f in (lambda i:i,t)]
p='jdhuff.c'
tag='METHODDEF(boolean)\ndecode_mcu ('
patch(p,tag,'''#ifdef __arm__
static const unsigned char s28_offsets[2][80]={'''+','.join(offsets)+'''};
#define S28_AT(k) (*(JCOEF *)((unsigned char *)(*block)+s28_order[k]))
#else
#define S28_AT(k) (*block)[jpeg_natural_order[k]]
#endif
'''+tag)
tag='coef_limit = cinfo->s17_discard ? 1 : entropy->coef_limit[blkn];'
patch(p,tag,tag+'''
#ifdef __arm__
      const unsigned char *s28_order=s28_offsets[coef_limit==64];
#endif''')
src=Path(p).read_text()
a=src.index('METHODDEF(boolean)\ndecode_mcu (')
b=src.index('      EndOfBlock:',a)
frag=src[a:b]
assert frag.count('(*block)[jpeg_natural_order[k]]')==1
patch(p,frag,frag.replace('(*block)[jpeg_natural_order[k]]','S28_AT(k)'))
patch(p,'(*block)[jpeg_natural_order[k]] = (JCOEF)nb;', 'S28_AT(k) = (JCOEF)nb;')
p='jddctmgr.c'
tag='\tfor (i = 0; i < DCTSIZE2; i++) {\n\t  ismtbl[i] = (ISLOW_MULT_TYPE) qtbl->quantval[i];\n\t}'
patch(p,tag,'''#ifdef __arm__
        if (compptr->DCT_h_scaled_size==8 && compptr->DCT_v_scaled_size==8) {
          unsigned short *q=(unsigned short*)ismtbl;
          unsigned high=0;
          for (i=0;i<64;i++) {
            unsigned v=qtbl->quantval[(i&7)*8+(i>>3)];
            q[i]=v;
            high|=v;
          }
          /* One marker per vector in the previous table's second half. */
          for (i=32;i<64;i+=4) ismtbl[i]=high>>15;
        } else
#endif
'''+tag)
p='jidctint.c'
src=Path(p).read_text()
a=src.index('    const int p=c[0]*q[0];')
b=src.index('#define COL(j,m)',a)
frag=src[a:b]
mod=frag.replace('c[0]*q[0]', 'c[0]*weights[0]').replace('c[1]*q[1]','c[8]*weights[8]').replace('c[i+8]*q[i+8]','c[8*i+1]*weights[8*i+1]')
assert 'c[8]*weights' in mod and 'c[8*i+1]*weights' in mod
patch(p,frag,'#ifdef __arm__\n    const unsigned short *weights=(const unsigned short*)q;\n'+mod+'#else\n'+frag+'#endif\n')


# IJG allocates each block contiguously; burst-clear one aligned MCU
# without taking 16 loop branches and 128 STRs for a 4:2:2 block.
tag='''          while (chunks--) {
            dst[0]=dst[1]=dst[2]=dst[3]=dst[4]=dst[5]=dst[6]=dst[7]=0;
            dst+=8;
          }'''
patch('jdcoefct.c',tag,'''#ifdef __arm__
          if (chunks==16) {
            _Static_assert(sizeof(JBLOCK)==128, "MCU burst clear");
            extern void s28_zero4(unsigned *);
            s28_zero4(dst);
          } else
#endif
'''+tag)


# The preceding suffix scan has proven that the last halfword is nonzero.
# Therefore a zero token always has a successor and can skip both the
# end test and the second taken branch. No speculative halfword loads.
pack28=pack27.replace('    mov r9,#0\n    mov r3,r7\n.Ls21ac:',
'''    mvn r9,#15
    mov r3,r7
.Ls28zero:
    add r9,r9,#16
.Ls21ac:''').replace('''.Ls28zero:
    add r9,r9,#16
    cmp r1,r8
    blo .Ls21ac
    b .Ls21eob
.Ls21general:''','.Ls21general:''')
assert pack28.count('.Ls28zero:')==1 and 'mvn r9,#15' in pack28
patch('jchuff.c',fmt(pack27),fmt(pack28))

