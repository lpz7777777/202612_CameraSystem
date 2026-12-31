#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S16 exact ARM quantization and small-symbol encoding after the S15 tuner."""
from pathlib import Path
import re


def edit(file, old, new):
    p = Path(file)
    source = p.read_text()
    if source.count(old) != 1:
        raise RuntimeError("Unexpected " + file + " fragment: " + old[:64])
    p.write_text(source.replace(old, new))


# Inputs are 64 signed 32-bit coefficients with their 32-bit S15
# reciprocal divisors. Keep exactly (product + 2**31) >> 32 by adding
# bit 31 of the low word into the signed high word. Store the low half
# of that sum in the very same zigzag order as S15.
code = Path("jcdctmgr.c").read_text()
begin = code.index('      out[0] = (JCOEF)(((long long)workspace[0]')
end = code.index('\n    }\n  }\n}\n',begin)
fallback = code[begin:end]
order = [(int(d), int(x), int(q)) for d,x,q in re.findall(
    r"out\[(\d+)\].*?workspace\[(\d+)\].*?divisors\[(\d+)\]", fallback)]
if not (sorted(d for d,_,_ in order) == list(range(64)) and
        all(i==x==q for i,(_,x,q) in enumerate(order))):
    raise RuntimeError("Unexpected quantizer order")
asm = ["""
.syntax unified
.arm
.section .text.s16_quant,"ax",%progbits
.align 2
.global s16_quant
.type s16_quant, %function
s16_quant:
    push {r4-r11,lr}
"""]
for i,(dst,_,_) in enumerate(order):
    r = i % 4
    if not r:
        asm.extend(("    ldmia r0!,{r3-r6}", "    ldmia r1!,{r7-r10}"))
    asm.extend((f"    smull r11,r12,r{7+r},r{3+r}",
                "    add r12,r12,r11,lsr #31", f"    strh r12,[r2,#{2*dst}]"))
asm.extend(("    pop {r4-r11,pc}", ".size s16_quant,.-s16_quant", ""))
Path("quant16.S").write_text("\n".join(asm))
edit("jcdctmgr.c",fallback,"""#ifdef __arm__
      typedef char s16_width_check[(sizeof(DCTELEM)==4 && sizeof(JCOEF)==2)?1:-1];
      extern void s16_quant(const DCTELEM *, const DCTELEM *, JCOEFPTR);
      s16_quant(workspace,divisors,out);
#else
""" + fallback + "\n#endif")

# A valid baseline Huffman code occupies <= 16 bits. Reuse the other
# 512 bytes of each derived table for 128 ready-to-emit (bits,width)
# pairs, covering runs 0..7 with coefficients -8..7. No new arena usage.
edit("jchuff.c","  unsigned int ehufco[256];",
     "  unsigned int pair16[128];\n  unsigned short ehufco[256];")
tag = "    dtbl->ehufsi[i] = huffsize[p];\n  }"
edit("jchuff.c",tag,tag+"""
  if (!isDC) {
    for (int t=0;t<128;t++) {
      int v=(t&15)-8;
      int n=v ? 32-__builtin_clz((unsigned)(v<0 ? -v:v)) : 0;
      int sym=(t&~15)+n;
      unsigned len=dtbl->ehufsi[sym], packed=0;
      if (v && len) {
        unsigned low=(unsigned)(v-(v<0)) & ((1u<<n)-1);
        unsigned word=((unsigned)dtbl->ehufco[sym]<<n)|low;
        packed=(word<<5)|(len+n);
      }
      dtbl->pair16[t]=packed;
    }
  }""")
edit("jchuff.c","    while (zeros>=16) { S15_EMIT(ac,240,0,0); zeros-=16; }",
"""    if (((unsigned)(val+8) | ((unsigned)zeros<<1)) < 16u) {
      unsigned packed=ac->pair16[(zeros<<4)+(val+8)];
      if (!packed) return FALSE;
      unsigned width=packed&31;
      pending+=width;
      buf=(buf<<width) | (packed>>5);
      while (pending>=8) {
        unsigned v=(buf>>(pending-=8))&255;
        *dst++=(JOCTET)v;
        if (v==255) *dst++=0;
      }
      zeros=0;
      continue;
    }
    while (zeros>=16) { S15_EMIT(ac,240,0,0); zeros-=16; }""")

# Separate read-only modes. Preserve all existing callers. In detail mode
# decode full-resolution rows directly and do not retain APP markers. A
# tile needs only the first APP1 and the existing checked IFD1 decoder.
edit("jstream.c","static void prepare(struct js_state *s)",
"""enum js_mode {JS_NORMAL, JS_DETAIL, JS_TILE};
static void prepare(struct js_state *s,enum js_mode mode)""")
edit("jstream.c","        jpeg_save_markers(d, JPEG_APP0+2, 0xffff);\n    }",
"""        jpeg_save_markers(d, JPEG_APP0+2, 0xffff);
    } else if (mode==JS_TILE) {
        jpeg_save_markers(d, JPEG_APP0+1, 0xffff);
    }""")
edit("jstream.c","    unsigned divisor = s->write ? 1u : 8u;",
"""    if (mode==JS_TILE) return;
    unsigned divisor = (s->write || mode==JS_DETAIL) ? 1u : 8u;""")
edit("jstream.c",
     "static int begin(void *arena, unsigned bytes, js_read_fn read, js_write_fn write,",
     "static int begin(enum js_mode mode, void *arena, unsigned bytes, js_read_fn read, js_write_fn write,")
edit("jstream.c","    if (write && bytes == 256u*1024u) requested = bytes;",
"""    if (write && bytes == 256u*1024u) requested = bytes;
    if (mode!=JS_NORMAL) {
        if (write || bytes<JS_PREVIEW_BYTES || bytes>JS_LARGE_ARENA_BYTES) return 0;
        requested = bytes;
    }""")
edit("jstream.c","    prepare(s);","    prepare(s,mode);")
edit("jstream.c","return write ? begin(arena,","return write ? begin(JS_NORMAL,arena,")
edit("jstream.c","return begin(arena,","return begin(JS_NORMAL,arena,")
edit("jthumbnail.inc","int js_thumbnail_read(void *arena, unsigned char *rgb)",
     "static int read_checked_thumb(void *arena, unsigned char *rgb)")
edit("jthumbnail.inc","    if (!s || s->active != JS_ACTIVE || !s->write ||\n",
     "    if (!s || s->active != JS_ACTIVE ||\n")
edit("jstream.c",'#include "jthumbnail.inc"',"""#include "jthumbnail.inc"

int js_thumbnail_read(void *arena,unsigned char *rgb)
{
    return arena && ((struct js_state *)arena)->write && read_checked_thumb(arena,rgb);
}

int js_detail_open(void *arena,unsigned bytes,js_read_fn read,void *opaque,
                   unsigned *width,unsigned *height)
{
    return begin(JS_DETAIL,arena,bytes,read,NULL,opaque,width,height);
}

int js_detail_skip(void *arena,unsigned first)
{
    struct js_state *s=arena;
    extern int s16_skip_mcus(j_decompress_ptr,unsigned);
    if (!s || s->active!=JS_ACTIVE || s->write || s->d.scale_denom!=1 ||
        first>=s->d.output_height || first<s->first_row ||
        first<s->d.output_scanline) return 0;
    if (__builtin_setjmp(s->escape)) return 0;
    if (!s16_skip_mcus(&s->d, first)) stop(s);
    s->first_row=first;
    return 1;
}

int js_tile_open(void *arena,unsigned bytes,js_read_fn read,void *opaque,
                 unsigned char *rgb)
{
    unsigned w,h;
    if (!rgb || !begin(JS_TILE,arena,bytes,read,NULL,opaque,&w,&h)) return 0;
    int ok=read_checked_thumb(arena,rgb);
    ((struct js_state *)arena)->active=0;
    return ok;
}
""")

# At the beginning of a detail read, consume only the entropy stream for
# complete MCU rows above the crop. There is no lookbehind (no fancy
# upsampling), no multi-scan or progressive coding. The first read uses
# the caller's row for the remaining 0..15 lines as well as its result.
edit("jstream.c","    unsigned active, remaining, thumb_valid;",
     "    unsigned active, remaining;\n    unsigned short thumb_valid, first_row;")
edit("jstream.c","""    if (!rgb || s->d.output_scanline >= s->d.output_height ||
        jpeg_read_scanlines(&s->d, &rgb, 1) != 1) stop(s);""",
"""    if (!rgb || s->d.output_scanline >= s->d.output_height) stop(s);
    do {
        if (jpeg_read_scanlines(&s->d, &rgb, 1) != 1) stop(s);
    } while (s->d.output_scanline <= s->first_row);""")
edit("jdcoefct.c","      /* Determine where data should go in output_buf and do the IDCT thing.",
"""      if (!output_buf) continue; /* S16: discard this complete MCU. */
      /* Determine where data should go in output_buf and do the IDCT thing.""")
with open("jdcoefct.c","a") as f:
    f.write("""
int s16_skip_mcus(j_decompress_ptr d,unsigned first)
{
    unsigned unit=d->max_v_samp_factor * d->min_DCT_v_scaled_size;
    if (!unit || d->output_iMCU_row * unit != d->output_scanline ||
        d->coef->decompress_data != decompress_onepass ||
        d->upsample->need_context_rows) return 0;
    while (first-d->output_scanline >= unit) {
        if (decompress_onepass(d,NULL)!=JPEG_ROW_COMPLETED) return 0;
        d->output_scanline += unit;
    }
    /* Reinitialize the upsampler's remaining-row count for this crop. */
    d->output_height -= d->output_scanline;
    (*d->upsample->start_pass)(d);
    d->output_height += d->output_scanline;
    return 1;
}
""")
