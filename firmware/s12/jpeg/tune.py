#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Specialize the temporary, checksum-pinned IJG v10 build for 700D."""
from pathlib import Path
import re

def replace(file, old, new):
    f=Path(file)
    s=f.read_text()
    if s.count(old) != 1:
        raise ValueError((file, old))
    f.write_text(s.replace(old,new))

def span(file, begin, end, new):
    s=Path(file).read_text()
    i=s.index(begin)
    j=s.index(end, i)
    replace(file, s[i:j], new)

replace('jstream.c','s->remaining = requested - offset;',
'''if (write && bytes >= JS_LARGE_ARENA_BYTES) requested = JS_LARGE_ARENA_BYTES;
    s->remaining = requested - offset;''')
replace('jstream.c','return (s->write ? JS_ARENA_BYTES : JS_PREVIEW_BYTES) - s->remaining;',
        'return (unsigned)(s->next - (const unsigned char *)s);')

fast = '''cinfo->max_h_samp_factor == 2 && cinfo->max_v_samp_factor == 1 &&
        !(cinfo->image_width & 15) && !(cinfo->image_height & 7) &&
        cinfo->in_color_space == JCS_RGB && cinfo->jpeg_color_space == JCS_YCbCr'''
replace('jcprepct.c', 'prep->pub.pre_process_data = pre_process_data;',
        'prep->pub.pre_process_data = pre_process_data;\n    if ('+fast+') return;')
replace('jccolor.c', '  /* Allocate and fill in the conversion tables. */',
        '  if ('+fast+') return;\n  /* Allocate and fill in the conversion tables. */')

replace('jcprepct.c', 'METHODDEF(void)\npre_process_data (',
        Path(__file__).with_name('fast422.inc').read_text()+'\nMETHODDEF(void)\npre_process_data (')
replace('jcprepct.c', '\n    /* Do color conversion to fill the conversion buffer. */',
'''
    if ('''+fast+''') {
      JDIMENSION row = (*out_row_group_ctr)++;
      s12_422(input_buf[(*in_row_ctr)++], output_buf[0][row],
              output_buf[1][row], output_buf[2][row], cinfo->image_width);
      --prep->rows_to_go;
      continue;
    }
    /* Do color conversion to fill the conversion buffer. */''')

# Only the ISLOW path is used. Its positive divisor is at least eight.
# Add one to ceil(2^32/q) so half steps always round away from zero.
# For 8-bit 8x8 FDCT, 2 * |coefficient| * q < 2^32, so non-ties
# round just as they do with integer division.
replace('jcdctmgr.c', '<< (compptr->component_needed ? 4 : 3);',
'''<< (compptr->component_needed ? 4 : 3);
        dtbl[i] = (DCTELEM)(0xffffffffu/(unsigned)dtbl[i]+2);''')
span('jcdctmgr.c','    { register DCTELEM temp, qval;', '\n  }\n}\n', '''    {
      JCOEFPTR out = coef_blocks[bi];
#pragma GCC unroll 4
      for (int i = 0; i < 64; i++) {
        int x = workspace[i];
        long long scaled = (long long)x * divisors[i];
        out[i] = (JCOEF)((scaled + 0x80000000LL) >> 32);
      }
    }''')

# ARMv5 CLZ handles the bit length of nonzero coefficients in constant time.
s=Path('jchuff.c').read_text()
s=re.sub(r'nbits = 0;\n    do nbits\+\+;[^\n]*\n    while \(\(temp >>= 1\)\);',
         'nbits = 32 - __builtin_clz((unsigned)temp);', s)
Path('jchuff.c').write_text(s)
# Combine most AC/DC code + value pairs within the 24-bit IJG reservoir.
replace('jchuff.c','LOCAL(boolean)\nencode_one_block (','''LOCAL(boolean)
s12_pair(working_state *state, unsigned code, int size, int temp, int bits)
{
  if (size && size+bits<=17)
    return emit_bits_s(state, (code << bits) | ((unsigned)temp & ((1u<<bits)-1)),
                       size+bits);
  return emit_bits_s(state, code, size) && emit_bits_s(state, (unsigned)temp, bits);
}

LOCAL(boolean)
encode_one_block (''')
for table,idx in [('dc','nbits'),('ac','temp')]:
    d=table+'tbl'
    old=f'    if (! emit_bits_s(state, {d}->ehufco[{idx}], {d}->ehufsi[{idx}]))'
    span('jchuff.c',old,'\n      return FALSE;\n\n    r = 0;' if table=='ac' else '\n      return FALSE;\n  }\n\n  /* Encode the AC',
         f'    if (!s12_pair(state, {d}->ehufco[{idx}], {d}->ehufsi[{idx}], temp2, nbits))')

# The workspace stores aligned 128-byte JBLOCKs. Avoid byte-at-a-time
# external memset implementations for the common four-block MCU.
replace('jdcoefct.c', 'MEMZERO(blkp, cinfo->blocks_in_MCU * SIZEOF(JBLOCK));',
'''{
          unsigned *dst = (unsigned *)blkp;
          unsigned chunks = (unsigned)cinfo->blocks_in_MCU * 4;
          while (chunks--) {
            dst[0]=dst[1]=dst[2]=dst[3]=dst[4]=dst[5]=dst[6]=dst[7]=0;
            dst+=8;
          }
        }''')

# ARMv5TE: limit code expansion to hot paths where -O2 reduced dynamic
# instruction counts. Keeping the DCT butterflies at -Os costs less on ARM.
for unit in ('jdmerge.c','jcdctmgr.c','jdhuff.c'):
    p=Path(unit)
    p.write_text('#pragma GCC optimize ("O2")\n'+p.read_text())
replace('jchuff.c','LOCAL(boolean)\ns12_pair(',
        'static inline __attribute__((always_inline)) boolean\ns12_pair(')
replace('jchuff.c','INLINE\nLOCAL(boolean)\nemit_bits_s (',
        'static inline __attribute__((always_inline)) boolean\nemit_bits_s (')
