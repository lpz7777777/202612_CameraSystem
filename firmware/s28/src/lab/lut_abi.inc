/* SPDX-License-Identifier: GPL-2.0-or-later
 * S28. Internal memory view, never accepted from a card as a descriptor.
 * Fixed-width fields followed by native pointers. Each page contains only
 * complete planes of the 33 x 33 x 33 RGB16 LUT, in increasing blue order. */
#define SF27_PLANE (33u*33u*6u)
#define SF27_MAX 11u
#define SF27_MAGIC 0x37544c53u
struct sf27_view {
    unsigned char header[64];
    unsigned magic,count;
    unsigned planes[SF27_MAX];
    unsigned char *page[SF27_MAX];
    const unsigned char *blue[256];
};
/* The size tag explicitly distinguishes a trusted in-memory view from
 * arbitrary/truncated legacy file bytes. HEADER is a verbatim BIN header. */
#define SF27_TAG (0x80000000u | (unsigned)sizeof(struct sf27_view))
