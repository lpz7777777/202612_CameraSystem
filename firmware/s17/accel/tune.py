#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Expose power-of-two IJG IDCT sizes for 700D's read-only album."""
from pathlib import Path

codec=Path("jstream.c")
src=codec.read_text()
def edit(a,b):
    global src
    if src.count(a)!=1:
        raise RuntimeError("Unexpected jstream.c fragment: "+a)
    src=src.replace(a,b)

edit("enum js_mode {JS_NORMAL, JS_DETAIL, JS_TILE};",
     "enum js_mode {JS_NORMAL, JS_DETAIL=1, JS_HALF=2, JS_QUARTER=4, JS_EIGHTH=8, JS_TILE=16};")
edit("unsigned divisor = (s->write || mode==JS_DETAIL) ? 1u : 8u;",
     "unsigned divisor = mode==JS_NORMAL ? (s->write ? 1u : 8u) : (unsigned)mode;")
edit("s->write || s->d.scale_denom!=1 ||","s->write ||")
edit("int js_detail_skip(void *arena,unsigned first)", """
/* The reader is always attached to the primary JPEG, not the IFD1.
 * Width, height and js_detail_skip's absolute row are in scaled pixels.
 * js_read returns one complete width*3 RGB888 scanline. */
int js_scaled_open(void *arena,unsigned bytes,js_read_fn read,void *opaque,
                   unsigned *width,unsigned *height,unsigned denominator)
{
    if (denominator!=1 && denominator!=2 && denominator!=4 && denominator!=8)
        return 0;
    return begin((enum js_mode)denominator,arena,bytes,read,NULL,opaque,width,height);
}

/* Select the smallest set of complete MCU columns spanning the horizontal
 * interval. Keep the scanline pitch and all RGB offsets unchanged. This
 * is a hint only. Unsupported layouts use the ordinary full-width read. */
int js_detail_window(void *arena,unsigned left,unsigned width)
{
    struct js_state *s=arena;
    if (!s || s->active!=JS_ACTIVE || s->write || s->first_row) return 0;
    j_decompress_ptr d=&s->d;
    if (!width || left>=d->output_width || width>d->output_width-left ||
        d->output_scanline || d->output_iMCU_row || d->do_fancy_upsampling ||
        d->max_v_samp_factor!=1 || d->max_h_samp_factor!=2 ||
        d->comp_info[0].h_samp_factor!=2 || d->out_color_space!=JCS_RGB)
        return 0;
    unsigned unit=d->comp_info[0].MCU_sample_width;
    if (unit<2 || unit>16 || (unit&(unit-1))) return 0;
    unsigned last=(left+width+unit-1)&~(unit-1);
    d->s17_left=left&~(unit-1);
    d->s17_right=last>d->output_width ? d->output_width:last;
    return 1;
}

int js_detail_skip(void *arena,unsigned first)""")
codec.write_text(src)

# This camera codec only accepts one 1x1, 2x1 or 2x2 component and two
# 1x1 chroma components. Bound the private workspace accordingly. The
# saved space more than covers the read-only ROI fields added below.
def patch(name, old, new):
    p=Path(name)
    s=p.read_text()
    if s.count(old)!=1:
        raise RuntimeError((name,old))
    p.write_text(s.replace(old,new))

patch("jpeglib.h","#define D_MAX_BLOCKS_IN_MCU   10","#define D_MAX_BLOCKS_IN_MCU    6")
patch("jpeglib.h","  JDIMENSION output_scanline;", """  unsigned short s17_left, s17_right;
  int s17_discard;
  JDIMENSION output_scanline;""")

# Complete rows above the ROI and columns outside it still update every
# DC predictor and consume the full Huffman stream, including restarts.
# Discarded blocks never reach IDCT, so coefficient clearing and AC
# storage can be omitted. jpeg_CreateDecompress zeroes all ROI fields.
patch("jdcoefct.c","  /* Loop to process as much as one whole iMCU row */",
"""  JDIMENSION first=0, end=cinfo->MCUs_per_row;
  if (cinfo->s17_right) {
    unsigned unit=cinfo->comp_info[0].MCU_sample_width;
    first=cinfo->s17_left/unit;
    end=(cinfo->s17_right+unit-1)/unit;
  }
  /* Loop to process as much as one whole iMCU row */""")
patch("jdcoefct.c","      if (cinfo->lim_Se)\t/* can bypass in DC only case */",
"""      cinfo->s17_discard = !output_buf || MCU_col_num<first || MCU_col_num>=end;
      if (cinfo->lim_Se && !cinfo->s17_discard)""")
patch("jdcoefct.c","      if (!output_buf) continue; /* S16: discard this complete MCU. */",
      "      if (cinfo->s17_discard) continue;")
source=Path("jdhuff.c").read_text()
start=source.index("\ndecode_mcu (")
tail=source[start:]
assert tail.count("coef_limit = entropy->coef_limit[blkn];")==1
patch("jdhuff.c",tail,tail.replace("coef_limit = entropy->coef_limit[blkn];",
     "coef_limit = cinfo->s17_discard ? 1 : entropy->coef_limit[blkn];"))

# Only enable windowing where no neighboring chroma values are needed
# outside the complete 4:2:2 MCU. Two IJG color paths are possible.
source=Path("jdmerge.c").read_text()
block=source[source.index("\nh2v1_merged_upsample ("):].split("\n}",1)[0]
patch("jdmerge.c",block,block.replace("  outptr = output_buf[0];","""  outptr = output_buf[0];
  JDIMENSION width=cinfo->output_width;
  if (cinfo->s17_right) {
    unsigned left=cinfo->s17_left;
    inptr0+=left; inptr1+=left/2; inptr2+=left/2;
    outptr+=left*RGB_PIXELSIZE;
    width=cinfo->s17_right-left;
  }""").replace("col = cinfo->output_width >> 1","col = width >> 1")
        .replace("if (cinfo->output_width & 1)","if (width & 1)"))
source=Path("jdcolor.c").read_text()
block=source[source.index("\nycc_rgb_convert ("):].split("\n}",1)[0]
patch("jdcolor.c",block,block.replace("    for (col = 0; col < num_cols; col++) {",
"""    if (cinfo->s17_right) {
      unsigned left=cinfo->s17_left;
      inptr0+=left; inptr1+=left; inptr2+=left;
      outptr+=left*RGB_PIXELSIZE;
      num_cols=cinfo->s17_right-left;
    }
    for (col = 0; col < num_cols; col++) {"""))

# Signed values wholly covered by the eight-bit prefix have at most
# seven magnitude bits. Retain their sign in the top byte and share
# the other byte with a summary of discardable coefficients.
patch("jdhuff.c","coeff*65536","coeff*16777216")
source=Path("jdhuff.c").read_text()
assert source.count("nb>>16")==2
source=source.replace("nb>>16","nb>>24").replace("nb & 255","nb & 15")
Path("jdhuff.c").write_text(source)
patch("jdhuff.c","  /* Validate symbols as being reasonable.",
"""  if (!isDC) {
    /* For discarded high frequencies, consume several symbols at once.
     * Only include complete nonzero symbols or ZRL fitting eight bits.
     * The normal path still handles EOB, longer codes and crossings. */
    for (unsigned prefix=0;prefix<256;prefix++) {
      unsigned used=0, advance=0;
      while (used<8) {
        unsigned n=dtbl->look_nbits[(prefix<<used)&255];
        unsigned bits=n&15, mag=(n>>8)&15, run=(n>>12)&15;
        if (!bits || used+bits+mag>8 || (!mag && run!=15)) break;
        used+=bits+mag; advance+=run+1;
      }
      if (advance && advance<=64)
        dtbl->look_nbits[prefix] |= (advance<<16)|(used<<4);
    }
  }

  /* Validate symbols as being reasonable.""")
source=Path("jdhuff.c").read_text()
macro=source[source.index('#define HUFF_DECODE('):].split('\n}\n',1)[0]+'\n}\n'
drop=macro.replace("HUFF_DECODE(","S17_DROP(").replace("DROP_BITS(nb & 15);",r"""unsigned jump=(nb>>16)&255; \
    if (jump && k+jump<=64) { \
      bits_left-=(nb>>4)&15; k+=jump-1; continue; \
    } \
    DROP_BITS(nb & 15);""")
patch("jdhuff.c",macro,macro+"\n"+drop)
source=Path("jdhuff.c").read_text()
start=source.index("\ndecode_mcu (")
tail=source[start:]
patch("jdhuff.c",tail,tail.replace('HUFF_DECODE(s, br_state, htbl, return FALSE, label3);','S17_DROP(s, br_state, htbl, return FALSE, label3);'))
