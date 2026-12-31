/* SPDX-License-Identifier: GPL-2.0-or-later
 * Decode one independent LZ4 block into a caller-owned tile. Validate
 * length extensions, offsets and exact output before the RLE blitter. */
static int art_unpack(const uint8_t *src, unsigned n, uint8_t *dst, unsigned cap)
{
    unsigned r=0,w=0;
    while (r<n)
    {
        unsigned token=src[r++], count=token>>4;
        if (count==15)
        {
            unsigned inc;
            do {
                if (r>=n || count>cap) return 0;
                inc=src[r++];count+=inc;
            } while (inc==255);
        }
        if (count>n-r || count>cap-w) return 0;
        memcpy(dst+w,src+r,count);
        w+=count; r+=count;
        if (r==n) return w==cap;
        if (n-r<2) return 0;
        unsigned distance=src[r]+256u*src[r+1];
        r+=2;
        if (!distance || distance>w) return 0;
        count=4+(token&15u);
        if (count==19)
        {
            unsigned inc;
            do {
                if (r>=n || count>cap) return 0;
                inc=src[r++];count+=inc;
            } while (inc==255);
        }
        if (count>cap-w) return 0;
        /* Forward copies permit short, self-repeating matches. */
        while (count--) { dst[w]=dst[w-distance];w++; }
    }
    return 0;
}
