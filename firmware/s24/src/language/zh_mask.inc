/* SPDX-License-Identifier: GPL-2.0-only
 * Four input columns -> 4, 5 or 8 screen columns. The 5-column
 * variant duplicates column four, matching floor(i * 15 / 12).
 * Reuse these immutable tiles even when text tasks preempt each other.
 */
static const uint8_t zh_tile[3][16] = {
    { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 },
    { 0, 3, 4, 7, 8, 11, 12, 15, 16, 19, 20, 23, 24, 27, 28, 31 },
    { 0, 3, 12, 15, 48, 51, 60, 63, 192, 195, 204, 207, 240, 243, 252, 255 }
};

static int draw_zh_glyph(font *rbf_font, int x, int y, const struct zh_glyph *glyph, int fontspec)
{
    int width = zh_glyph_width(rbf_font);
    int advance = zh_glyph_advance(rbf_font, glyph);
    int height = zh_glyph_height(rbf_font);
    int fg = FG_COLOR(fontspec);
    int bg = BG_COLOR(fontspec);
    uint8_t *bmp = bmp_vram();

    if (!bmp) return advance;
    if (!(fontspec & SHADOW_MASK) && bg != NO_BG_ERASE)
        bmp_fill(bg, x, y, advance, rbf_font->hdr.height);

    /* Bit 31 represents the outer pixel at x-1. Clip once per glyph.
     * Spans include the one-pixel outline and never exceed 26 bits. */
    if (x >= BMP_W_MINUS - 24 && x <= BMP_W_PLUS)
    {
        const uint8_t *tile = zh_tile[width == 24 ? 2 : width == 15 ? 1 : 0];
        int chunk = width / 3;
        x--;
        y += (rbf_font->hdr.height - height) / 2;
        uint32_t clip = ~0u;
        if (x < BMP_W_MINUS) clip >>= BMP_W_MINUS - x;
        if (x > BMP_W_PLUS - 32) clip &= ~0u << (x + 32 - BMP_W_PLUS);

        /* Sliding vertical window over the scaled bits. A mask union
         * draws each output pixel once, including overlapping borders.
         * The two trailing empty rows flush foreground and outline. */
        uint32_t prev = 0, ink = 0;
        int row = -1;
        for (int src = 0; src <= 17; src++)
        {
            uint32_t next = 0;
            int end = height + src - 16;
            if (src < 16)
            {
                unsigned bits = glyph->rows[src];
                next = tile[(bits >> 8) & 15];
                next = (next << chunk) | tile[(bits >> 4) & 15];
                next = ((next << chunk) | tile[bits & 15]) << (31 - width);
                end = src * height >> 4;
            }
            while (row < end)
            {
                uint32_t mask = ink;
                if (fontspec & SHADOW_MASK)
                {
                    mask |= prev;
                    if (row + 1 == end) mask |= next;
                    mask |= (mask << 1) | (mask >> 1);
                }
                mask &= clip;
                int yy = y + row;
                if (yy >= BMP_H_MINUS && yy < BMP_H_PLUS)
                {
                    while (mask)
                    {
                        unsigned dx = __builtin_clz(mask);
                        uint32_t bit = 0x80000000u >> dx;
                        /* EOS 700D DryOS uses an 8 bpp indexed bitmap. */
                        bmp[yy * BMPPITCH + x + (int)dx] = (ink & bit) ? fg : bg;
                        mask ^= bit;
                    }
                }
                prev = ink;
                row++;
            }
            ink = next;
        }
    }
    ml_refresh_display_needed = 1;
    return advance;
}
