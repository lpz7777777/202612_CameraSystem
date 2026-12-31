/* SPDX-License-Identifier: GPL-2.0-or-later
 * Sequential Huffman emitter for the S14 scan-order coefficient blocks.
 * Codes and magnitudes are combined into a right-justified reservoir.
 * Nothing is committed until the entire block is complete. A rare long
 * symbol can thus fall back to the generic routine, which overwrites any
 * speculative bytes from the original cursor. With at most 64 symbols of
 * <=25 bits plus 7 pending bits and byte stuffing the limit is 400 bytes.
 */
static __attribute__((noinline,optimize("O2"))) boolean
s15_pack(working_state *state, JCOEFPTR block, int last_dc_val,
         c_derived_tbl *dc, c_derived_tbl *ac)
{
  JOCTET *dst=state->next_output_byte;
  int pending=state->cur.put_bits;
  unsigned buf=((unsigned)state->cur.put_buffer & 0xffffffu)>>(24-pending);
  const unsigned *pairs=(const unsigned *)block;
  int last=63;
#define S15_EMIT(tbl,sym,n,low) do { \
    int hlen=(tbl)->ehufsi[(sym)]; \
    unsigned coded=(tbl)->ehufco[(sym)]; \
    int width=hlen+(n); \
    if (!hlen || width>25) return FALSE; \
    pending+=width; \
    buf=(buf<<width) | (coded<<(n)) | ((unsigned)(low)&((1u<<(n))-1)); \
    while (pending>=8) { \
      unsigned v=(buf>>(pending-=8))&255; \
      *dst++=(JOCTET)v; \
      if (v==255) *dst++=0; \
    } \
  } while (0)
  int d=block[0]-last_dc_val;
  int dn=d ? 32-__builtin_clz((unsigned)(d<0?-d:d)) : 0;
  if (dn>11) return FALSE;
  S15_EMIT(dc,dn,dn,d-(d<0));
  while (last>=7 && !(pairs[last/2]|pairs[last/2-1]|pairs[last/2-2]|pairs[last/2-3]))
    last-=8;
  while (last>=1 && !block[last]) --last;
  int zeros=0;
  for (int k=1;k<=last;++k) {
    int val=block[k];
    if (!val) { ++zeros; continue; }
    while (zeros>=16) { S15_EMIT(ac,240,0,0); zeros-=16; }
    int n=32-__builtin_clz((unsigned)(val<0?-val:val));
    if (n>10) return FALSE;
    int sym=(zeros<<4)+n;
    S15_EMIT(ac,sym,n,val-(val<0));
    zeros=0;
  }
  if (last<63) S15_EMIT(ac,0,0,0);
#undef S15_EMIT
  state->cur.put_buffer=(INT32)(buf<<(24-pending));
  state->cur.put_bits=pending;
  state->free_in_buffer-=(size_t)(dst-state->next_output_byte);
  state->next_output_byte=dst;
  return TRUE;
}
