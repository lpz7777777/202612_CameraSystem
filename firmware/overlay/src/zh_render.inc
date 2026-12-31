/* Adapted for EOS 700D from LANMIN / pansy2000/magiclantern_zh-cn,
 * dde6491804fef9075889d22d9b70069dc097367f. GPL-2.0. See firmware/NOTICE.md. */
static uint32_t utf8_next(const char **text)
{
    const unsigned char *s = (const unsigned char *) *text;
    if (s[0] < 0x80)
    {
        (*text)++;
        return s[0];
    }
    if ((s[0] & 0xe0) == 0xc0 && (s[1] & 0xc0) == 0x80)
    {
        *text += 2;
        return ((s[0] & 0x1f) << 6) | (s[1] & 0x3f);
    }
    if ((s[0] & 0xf0) == 0xe0 && (s[1] & 0xc0) == 0x80 && (s[2] & 0xc0) == 0x80)
    {
        *text += 3;
        return ((s[0] & 0x0f) << 12) | ((s[1] & 0x3f) << 6) | (s[2] & 0x3f);
    }
    (*text)++;
    return '?';
}

static const struct zh_glyph *zh_find_glyph(uint32_t codepoint)
{
    if (!zh_pack || codepoint < 128) return 0;
    int lo = 0;
    int hi = zh_header->glyph_count - 1;
    while (lo <= hi)
    {
        int mid = lo + (hi - lo) / 2;
        if (codepoint == zh_glyphs[mid].codepoint) return &zh_glyphs[mid];
        if (codepoint < zh_glyphs[mid].codepoint) hi = mid - 1;
        else lo = mid + 1;
    }
    return 0;
}

static int zh_glyph_width(font *rbf_font)
{
    if (rbf_font->hdr.height >= 28) return 24;
    if (rbf_font->hdr.height >= 20) return 15;
    return 12;
}

static int zh_glyph_height(font *rbf_font)
{
    if (rbf_font->hdr.height >= 28) return 32;
    if (rbf_font->hdr.height >= 20) return 20;
    return 16;
}

static int zh_glyph_advance(font *rbf_font, const struct zh_glyph *glyph)
{
    return MAX(1, glyph->advance * zh_glyph_width(rbf_font) / 12);
}

static int utf8_char_width(font *rbf_font, uint32_t codepoint)
{
    const struct zh_glyph *glyph = zh_find_glyph(codepoint);
    return glyph ? zh_glyph_advance(rbf_font, glyph)
                 : rbf_char_width(rbf_font, codepoint < 0x100 ? codepoint : '?');
}

static int draw_zh_glyph(font *rbf_font, int x, int y, const struct zh_glyph *glyph, int fontspec)
{
    int width = zh_glyph_width(rbf_font);
    int advance = zh_glyph_advance(rbf_font, glyph);
    int height = zh_glyph_height(rbf_font);
    int y_offset = (rbf_font->hdr.height - height) / 2;
    int fg = FG_COLOR(fontspec);
    int bg = BG_COLOR(fontspec);
    uint8_t *bmp = bmp_vram();

    if (!bmp) return advance;

    if (!(fontspec & SHADOW_MASK) && bg != NO_BG_ERASE)
        bmp_fill(bg, x, y, advance, rbf_font->hdr.height);

    for (int pass = (fontspec & SHADOW_MASK) ? 0 : 1; pass < 2; pass++)
    {
        for (int row = 0; row < 16; row++)
        {
            for (int col = 0; col < 12; col++)
            {
                if (!(glyph->rows[row] & (1 << (11 - col)))) continue;
                int px = x + col * width / 12;
                int px_end = x + (col + 1) * width / 12;
                int py = y + y_offset + row * height / 16;
                int py_end = y + y_offset + (row + 1) * height / 16;
                int border = pass == 0 ? 1 : 0;
                int color = pass == 0 ? bg : fg;
                for (int yy = py - border; yy < py_end + border; yy++)
                {
                    for (int xx = px - border; xx < px_end + border; xx++)
                    {
                        if (xx >= BMP_W_MINUS && xx < BMP_W_PLUS && yy >= BMP_H_MINUS && yy < BMP_H_PLUS)
                            bmp_putpixel_fast(bmp, xx, yy, color);
                    }
                }
            }
        }
    }
    ml_refresh_display_needed = 1;
    return advance;
}

static int utf8_line_width(font *rbf_font, const char *str)
{
    int width = 0;
    while (*str && *str != '\n')
    {
        uint32_t codepoint = utf8_next(&str);
        width += utf8_char_width(rbf_font, codepoint);
    }
    return width;
}

int rbf_utf8_str_width(font *rbf_font, const char *str)
{
    int width = 0;
    int max_width = 0;
    while (*str)
    {
        uint32_t codepoint = utf8_next(&str);
        if (codepoint == '\n')
        {
            max_width = MAX(width, max_width);
            width = 0;
        }
        else
        {
            width += utf8_char_width(rbf_font, codepoint);
        }
    }
    return MAX(width, max_width);
}

int rbf_utf8_strlen_clipped(font *rbf_font, const char *str, int max_width)
{
    int width = 0;
    const char *start = str;
    while (*str)
    {
        const char *next = str;
        uint32_t codepoint = utf8_next(&next);
        int char_width = utf8_char_width(rbf_font, codepoint);
        if (width + char_width > max_width) break;
        width += char_width;
        str = next;
    }
    return str - start;
}

static int draw_utf8_line(font *rbf_font, int x, int y, const char *str, int fontspec, int max_width)
{
    int width = 0;
    while (*str && *str != '\n')
    {
        uint32_t codepoint = utf8_next(&str);
        int char_width = utf8_char_width(rbf_font, codepoint);
        if (max_width && width + char_width > max_width) break;

        const struct zh_glyph *glyph = zh_find_glyph(codepoint);
        width += glyph
            ? draw_zh_glyph(rbf_font, x + width, y, glyph, fontspec)
            : rbf_draw_char(rbf_font, x + width, y, codepoint < 0x100 ? codepoint : '?', fontspec);
    }
    return width;
}

int rbf_draw_utf8_string(font *rbf_font, int x, int y, const char *str, int fontspec)
{
    int requested_width = FONT_GET_TEXT_WIDTH(fontspec);
    int result = requested_width ? requested_width : rbf_utf8_str_width(rbf_font, str);

    while (*str)
    {
        int content_width = utf8_line_width(rbf_font, str);
        int line_width = requested_width ? requested_width : content_width;
        int draw_x = x;

        if ((fontspec & FONT_ALIGN_MASK) == FONT_ALIGN_CENTER)
            draw_x = x - line_width / 2 + (line_width - content_width) / 2;
        else if ((fontspec & FONT_ALIGN_MASK) == FONT_ALIGN_RIGHT)
            draw_x = x - line_width + line_width - content_width;

        if ((fontspec & FONT_ALIGN_FILL) && !(fontspec & SHADOW_MASK))
        {
            int fill_x = (fontspec & FONT_ALIGN_MASK) == FONT_ALIGN_CENTER ? x - line_width / 2
                       : (fontspec & FONT_ALIGN_MASK) == FONT_ALIGN_RIGHT  ? x - line_width
                       : x;
            bmp_fill(BG_COLOR(fontspec), fill_x, y, line_width, rbf_font->hdr.height);
        }

        draw_utf8_line(rbf_font, draw_x, y, str, fontspec, requested_width);
        while (*str && *str != '\n') str++;
        if (*str == '\n')
        {
            str++;
            y += rbf_font->hdr.height;
        }
    }
    return result;
}
