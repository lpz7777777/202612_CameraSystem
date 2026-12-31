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
    if (codepoint < 128 || !zh_pack) return 0;
    /* A naturally aligned pointer is the complete cache entry. Glyphs
     * live for the entire boot. Concurrent replacements only cost a miss. */
    static const struct zh_glyph * volatile hot[64];
    unsigned slot = (codepoint ^ (codepoint >> 6)) & 63;
    const struct zh_glyph *hit = hot[slot];
    if (hit && hit->codepoint == codepoint) return hit;
    int lo = 0;
    int hi = zh_header->glyph_count - 1;
    while (lo <= hi)
    {
        int mid = lo + (hi - lo) / 2;
        if (codepoint == zh_glyphs[mid].codepoint)
        {
            const struct zh_glyph *found = &zh_glyphs[mid];
            hot[slot] = found;
            return found;
        }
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

#include "zh_mask.inc"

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
        const struct zh_glyph *glyph = zh_find_glyph(codepoint);
        if (max_width)
        {
            int advance = glyph ? zh_glyph_advance(rbf_font, glyph)
                : rbf_char_width(rbf_font, codepoint < 0x100 ? codepoint : '?');
            if (width + advance > max_width) break;
        }
        width += glyph
            ? draw_zh_glyph(rbf_font, x + width, y, glyph, fontspec)
            : rbf_draw_char(rbf_font, x + width, y, codepoint < 0x100 ? codepoint : '?', fontspec);
    }
    return width;
}

int rbf_draw_utf8_string(font *rbf_font, int x, int y, const char *str, int fontspec)
{
    int requested_width = FONT_GET_TEXT_WIDTH(fontspec);
    int result = requested_width;

    while (*str)
    {
        int content_width = (fontspec & (FONT_ALIGN_MASK | FONT_ALIGN_FILL)) ? utf8_line_width(rbf_font, str) : 0;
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

        int drawn = draw_utf8_line(rbf_font, draw_x, y, str, fontspec, requested_width);
        if (!requested_width && drawn > result) result = drawn;
        while (*str && *str != '\n') str++;
        if (*str == '\n')
        {
            str++;
            y += rbf_font->hdr.height;
        }
    }
    return result;
}
