#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Further specializations for the single-scan baseline codec."""
from pathlib import Path
import re

def replace(file, old, new):
    f=Path(file)
    s=f.read_text()
    if s.count(old) < 1:
        raise ValueError((file, old))
    f.write_text(s.replace(old,new,1))

def span(file, begin, end, new):
    s=Path(file).read_text()
    i=s.index(begin)
    j=s.index(end, i)
    replace(file, s[i:j], new)

# The encoder only uses sequential baseline mode and never optimizes
# Huffman tables. Store coefficients directly in scan order and locate
# trailing zeros a pair at a time. DC remains at offset 0 (padding MCUs).
s=Path('jutils.c').read_text().split('jpeg_natural_order[DCTSIZE2+16] = {',1)[1]
order=list(map(int,re.findall(r'\d+',s)[:64]))
assert sorted(order)==list(range(64))
q='\n'.join('      out[%d] = (JCOEF)(((long long)workspace[%d] * divisors[%d] + 0x80000000LL) >> 32);'%(order.index(i),i,i) for i in range(64))
span('jcdctmgr.c','#pragma GCC unroll 4','\n    }\n  }\n}\n',q)
replace('jchuff.c','''  for (k = 1; k <= Se; k++) {
    if ((temp = block[natural_order[k]]) == 0) {
      r++;
      continue;
    }

    /* if run length > 15''','''  /* JBLOCKs in this build are 8-byte-aligned, 64 x int16_t. */
  const unsigned *pairs=(const unsigned *)block;
  while(Se>=7 && !(pairs[Se/2] | pairs[Se/2-1] | pairs[Se/2-2] | pairs[Se/2-3])) Se-=8;
  while(Se>=1 && !block[Se]) Se--;
  for (k = 1; k <= Se; k++) {
    if ((temp = block[k]) == 0) {
      r++;
      continue;
    }

    /* if run length > 15''')
replace('jchuff.c','''  if (r > 0)
    if (! emit_bits_s(state, actbl->ehufco[0],''','''  if (Se<63)
    if (! emit_bits_s(state, actbl->ehufco[0],''')

replace('jidctint.c','GLOBAL(void)\njpeg_idct_islow (',
        Path(__file__).with_name('sparse.inc').read_text()+'\nGLOBAL(void)\njpeg_idct_islow (')
replace('jidctint.c','  /* Pass 1: process columns from input, store into work array.', '''  if(s14_sparse(coef_block)) {
    s14_idct4(coef_block, (ISLOW_MULT_TYPE *)compptr->dct_table, output_buf,
              output_col, range_limit);
    return;
  }
  /* Pass 1: process columns from input, store into work array.''')

# The inherited fast path dispatch requires complete 16x8 MCUs.
replace('jcprepct.c','      s12_422(input_buf[', '''#ifdef __arm__
      extern void s14_422(const unsigned char *, unsigned char *,
                          unsigned char *, unsigned char *, unsigned);
      s14_422(input_buf[
#else
      s12_422(input_buf[
#endif
''')

# The encoder consumes 16 bytes from the first luma row in each MCU.
# After successful entropy coding, recycle 12 of those bytes to keep
# the six coefficients required for one pair of preview pixels.
replace('jccoefct.c','  JBLOCK blk_buffer[C_MAX_BLOCKS_IN_MCU];',
        '  JCOEFPTR screen;\n  JBLOCK blk_buffer[C_MAX_BLOCKS_IN_MCU];')
replace('jccoefct.c','    coef->whole_image[0] = NULL;', '    coef->screen = NULL;\n    coef->whole_image[0] = NULL;')
replace('jccoefct.c','  /* Loop to write as much as one whole iMCU row */', '''  if (cinfo->image_width==5184 && cinfo->image_height==3456 &&
      cinfo->max_h_samp_factor==2 && cinfo->max_v_samp_factor==1 &&
      cinfo->MCUs_per_row==324 && cinfo->blocks_in_MCU==4 &&
      cinfo->comps_in_scan==3 && cinfo->jpeg_color_space==JCS_YCbCr &&
      cinfo->comp_info[0].quant_tbl_no==0 && cinfo->comp_info[1].quant_tbl_no==1 &&
      cinfo->comp_info[2].quant_tbl_no==1 && sizeof(JCOEF)==2)
    coef->screen=(JCOEFPTR)input_buf[0][0];
  /* Loop to write as much as one whole iMCU row */''')
replace('jccoefct.c','''    }
    /* Completed an MCU row, but perhaps not an iMCU row */''','''      if (coef->screen) {
        JCOEFPTR p=coef->screen+MCU_col_num*6;
        p[0]=coef->blk_buffer[0][0]; p[1]=coef->blk_buffer[1][0];
        p[2]=coef->blk_buffer[2][0]; p[3]=coef->blk_buffer[2][1];
        p[4]=coef->blk_buffer[3][0]; p[5]=coef->blk_buffer[3][1];
      }
    }
    /* Completed an MCU row, but perhaps not an iMCU row */''')
with open('jccoefct.c','a') as f:
    f.write('\n'+Path(__file__).with_name('screen.inc').read_text())
with open('jstream.c','a') as f:
    f.write('''
extern int s14_screen_row(j_compress_ptr cinfo, unsigned char *out);
int js_screen(void *arena,unsigned char *rgb)
{
    struct js_state *s=arena;
    if (!s || s->active!=JS_ACTIVE || !s->write || !rgb ||
        !s->c.next_scanline || (s->c.next_scanline&7u)) return 0;
    return s14_screen_row(&s->c,rgb);
}
''')

# Explicitly requested 256 KiB arena only. Other calls retain the existing
# 320/512 KiB and preview limits. All sizes still use the bounded allocator.
replace('jstream.c','    unsigned requested = write ? JS_ARENA_BYTES : JS_PREVIEW_BYTES;',
'''    unsigned requested = write ? JS_ARENA_BYTES : JS_PREVIEW_BYTES;
    if (write && bytes == 256u*1024u) requested = bytes;''')

# One 32-bit AC/DC lookup per byte. The bottom two bytes are consumption
# and symbol. If the 8-bit prefix completely describes a nonzero value,
# the top half holds the decoded signed coefficient. A missing code or a
# code whose magnitude needs more bits still enters IJG's normal path.
replace('jdhuff.c','  UINT8 look_sym[1<<HUFF_LOOKAHEAD]; /* symbol, or unused */','')
replace('jdhuff.c','''	dtbl->look_nbits[lookbits] = l;
	dtbl->look_sym[lookbits] = htbl->huffval[p];''','''        int sym = htbl->huffval[p], n = sym & 15, coeff = 0;
        if (n && n+l <= 8) {
          coeff = (lookbits >> (8-n-l)) & ((1<<n)-1);
          if (coeff < (1<<(n-1))) coeff -= (1<<n)-1;
        }
        dtbl->look_nbits[lookbits] = l | (sym<<8) | (coeff*65536);''')
replace('jdhuff.c','DROP_BITS(nb);','DROP_BITS(nb & 255);')
replace('jdhuff.c','result = htbl->look_sym[look];','result = (nb>>8)&255;')
src=Path('jdhuff.c').read_text()
macro=src[src.index('#define HUFF_DECODE('):].split('\n}\n',1)[0]+'\n}\n'
ac=macro.replace('HUFF_DECODE(', 'S15_AC(').replace('DROP_BITS(nb & 255);',r'''if (nb>>16) { \
      bits_left -= (nb & 255) + ((nb>>8)&15); \
      k += (nb>>12)&15; \
      (*block)[jpeg_natural_order[k]] = (JCOEF)(nb>>16); \
      continue; \
    } \
    DROP_BITS(nb & 255);''')
replace('jdhuff.c',macro,macro+'\n'+ac)
src=Path('jdhuff.c').read_text()
i=src.index('\ndecode_mcu (')
assert src[i:].count('HUFF_DECODE(s, br_state, htbl, return FALSE, label2);')==1
Path('jdhuff.c').write_text(src[:i]+src[i:].replace('HUFF_DECODE(s, br_state, htbl, return FALSE, label2);','S15_AC(s, br_state, htbl, return FALSE, label2);'))

# Fast refill is limited to three ordinary bytes. Markers, short reads,
# stuffing and suspension fall through to the IJG reference procedure.
replace('jdhuff.c','    while (bits_left < MIN_GET_BITS) {','''    if ((unsigned)bits_left<=8 && bytes_in_buffer>=3) {
      unsigned a=next_input_byte[0], b=next_input_byte[1], d=next_input_byte[2];
      if (((a+1)|(b+1)|(d+1)) < 256) {
        state->next_input_byte = next_input_byte+3;
        state->bytes_in_buffer = bytes_in_buffer-3;
        state->get_buffer = (get_buffer<<24)|(a<<16)|(b<<8)|d;
        state->bits_left = bits_left + 24;
        return TRUE;
      }
    }
    while (bits_left < MIN_GET_BITS) {''')

replace('jchuff.c','LOCAL(boolean)\nencode_one_block (',
        Path(__file__).with_name('pack.inc').read_text()+'\nLOCAL(boolean)\nencode_one_block (')
replace('jchuff.c','  /* Encode the DC coefficient difference per section F.1.2.1 */',
'''  if (Se==63 && max_coef_bits==11 && state->free_in_buffer>400 &&
      s15_pack(state,block,last_dc_val,dctbl,actbl)) return TRUE;
  /* Encode the DC coefficient difference per section F.1.2.1 */''')
