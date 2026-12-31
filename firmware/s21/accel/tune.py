#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S21 additions to the throwaway S18 IJG v10 tree."""
from pathlib import Path
base=Path(__file__).resolve().parent

def patch(unit, old, new):
    path=Path(unit)
    src=path.read_text()
    if src.count(old)!=1:
        raise RuntimeError(f'unexpected {unit}: {old[:64]}')
    path.write_text(src.replace(old,new))

# S18 never calls js_screen. Omit the old viewer's separate per-MCU
# decimation, keeping the Exif IFD1 codec and real JPEG preview unchanged.
c=Path('jccoefct.c').read_text()
patch('jccoefct.c',c[c.index('  if (cinfo->image_width==5184'):c.index('  /* Loop to write as much as one whole iMCU row */')],'')
patch('jccoefct.c',c[c.index('      if (coef->screen) {'):c.index('    }\n    /* Completed an MCU row, but perhaps not an iMCU row */')],'')

# AC table entries which include both a complete short nonzero code and
# its magnitude store the *combined* bit count in the free high nibble.
# The viewer-only skip summary can no longer run in this codec.
d=Path('jdhuff.c').read_text()
cut=d.index('  if (!isDC) {\n    /* For discarded high frequencies')
patch('jdhuff.c',d[cut:d.index('  /* Validate symbols as being reasonable.',cut)],'')
patch('jdhuff.c','(coeff*16777216)','(coeff*16777216) | ((l+n)<<16)')
patch('jdhuff.c','bits_left -= (nb & 15) + ((nb>>8)&15);','bits_left -= (nb >> 16)&255;')
d=Path('jdhuff.c').read_text()
cut=d.index('#define S17_DROP(')
patch('jdhuff.c',d[cut:d.index('\n}\n',cut)+3],'')
patch('jdhuff.c','S17_DROP(s, br_state, htbl, return FALSE, label3);',
      'HUFF_DECODE(s, br_state, htbl, return FALSE, label3);')
patch('jdhuff.c','if (nb>>24)', 'if (__builtin_expect(nb>>24, 1))')
# Fast refill at the AC site. No speculative read at the end of a buffer,
# no consumption beyond an FF byte, no attempt to bypass restart handling.
d=Path('jdhuff.c').read_text()
head=d.index('#define S15_AC(')
old=d[head:d.index('  look = PEEK_BITS',head)]
patch('jdhuff.c',old,old.split('  if (bits_left < HUFF_LOOKAHEAD)')[0]+r'''  if (__builtin_expect(bits_left < HUFF_LOOKAHEAD,0)) { \
    const JOCTET *s21 = state.next_input_byte; \
    if (state.bytes_in_buffer>=3 && !state.cinfo->unread_marker && \
        (((s21[0]+1)|(s21[1]+1)|(s21[2]+1))<256)) { \
      get_buffer = ((unsigned)get_buffer<<24) | ((unsigned)s21[0]<<16) | (s21[1]<<8) | s21[2]; \
      bits_left+=24; state.bytes_in_buffer-=3; state.next_input_byte=s21+3; \
    } else { \
'''+old[old.index('    if (! jpeg_fill'):]+ '  } \\\n')

# Keep the original 4x4 partial kernel. Degenerate low-frequency input
# uses the same rounding with provably zero multipliers omitted.
patch('jidctint.c','    s14_idct4(coef_block, (ISLOW_MULT_TYPE *)compptr->dct_table, output_buf,',
      '''    const unsigned *w=(const unsigned *)coef_block;
    if (!(w[1]|w[5]|w[8]|w[9]|w[12]|w[13])) {
      s21_idct2(coef_block,(ISLOW_MULT_TYPE *)compptr->dct_table,output_buf,
                output_col,range_limit);
      return;
    }
    s14_idct4(coef_block, (ISLOW_MULT_TYPE *)compptr->dct_table, output_buf,''')
patch('jidctint.c','GLOBAL(void)\njpeg_idct_islow (',(base/'idct2.inc').read_text()+'\nGLOBAL(void)\njpeg_idct_islow (')

# Use a register-resident ARM emitter. Assert every machine-code offset.
import json
src=Path('jchuff.c').read_text()
start=src.index('static __attribute__((noinline,optimize("O2"))) boolean\ns15_pack')
finish=src.index('\n#undef S15_EMIT',start)
finish=src.index('\n}',finish)+2
patch('jchuff.c',src[start:finish],'''#if defined(__arm__) && !defined(__thumb__)
#define S21_OFFSET(t, field, n) _Static_assert(__builtin_offsetof(t,field)==n, #field)
S21_OFFSET(working_state,next_output_byte,0);
S21_OFFSET(working_state,free_in_buffer,4);
S21_OFFSET(working_state,cur.put_buffer,8);
S21_OFFSET(working_state,cur.put_bits,12);
S21_OFFSET(c_derived_tbl,pair16,0);
S21_OFFSET(c_derived_tbl,ehufco,512);
S21_OFFSET(c_derived_tbl,ehufsi,1024);
_Static_assert(sizeof(JCOEF)==2 && sizeof(JBLOCK)==128,"coefficient layout");
extern boolean s21_pack(working_state *, JCOEFPTR, int, c_derived_tbl *, c_derived_tbl *);
#define s15_pack s21_pack
__asm__(
'''+ '\n'.join(json.dumps(s) for s in (base/'pack.S').read_text().splitlines(keepends=True))+
'\n);\n#else\n'+src[start:finish]+'\n#endif')
