/* Adapted for EOS 700D from LANMIN / pansy2000/magiclantern_zh-cn,
 * dde6491804fef9075889d22d9b70069dc097367f. GPL-2.0. See firmware/NOTICE.md. */
#include "config.h"
CONFIG_INT("menu.language", ml_language, 1);

#define ZH_PACK_MAGIC 0x31485A4D

struct zh_pack_header
{
    uint32_t magic;
    uint32_t version;
    uint32_t size;
    uint32_t translation_count;
    uint32_t glyph_count;
    uint32_t translation_offset;
    uint32_t glyph_offset;
};

struct zh_translation
{
    uint32_t english_offset;
    uint32_t chinese_offset;
};

struct zh_glyph
{
    uint16_t codepoint;
    uint16_t advance;
    uint16_t rows[16];
};

static const struct zh_glyph *zh_find_glyph(uint32_t codepoint);
static int zh_glyph_advance(font *rbf_font, const struct zh_glyph *glyph);
static int draw_zh_glyph(font *rbf_font, int x, int y, const struct zh_glyph *glyph, int fontspec);

SIZE_CHECK_STRUCT(zh_pack_header, 28);
SIZE_CHECK_STRUCT(zh_translation, 8);
SIZE_CHECK_STRUCT(zh_glyph, 36);

static uint8_t * volatile zh_pack;
static const struct zh_pack_header *zh_header;
static const struct zh_translation *zh_translations;
static const struct zh_glyph *zh_glyphs;

static int zh_range_valid(uint32_t offset, uint32_t count, uint32_t item_size, uint32_t size)
{
    return offset <= size && count <= (size - offset) / item_size;
}

static int zh_has_nul(const uint8_t *text, uint32_t size)
{
    while (size--)
        if (!*text++) return 1;
    return 0;
}

static void zh_load_from_card(void)
{
    uint32_t size;
    if (FIO_GetFileSize("ML/data/zh_cn.bin", &size) ||
        size < sizeof(struct zh_pack_header) || size > 512 * 1024) return;
    int file_size = 0;
    uint8_t *file_data = read_entire_file("ML/data/zh_cn.bin", &file_size);
    if (!file_data) return;
    if (file_size != (int) size)
    {
        fio_free(file_data);
        return;
    }

    uint8_t *data = malloc(file_size);
    if (!data)
    {
        fio_free(file_data);
        return;
    }
    memcpy(data, file_data, file_size);
    fio_free(file_data);

    const struct zh_pack_header *header = (const void *) data;
    if (header->magic != ZH_PACK_MAGIC || header->version != 2 ||
        header->size != (uint32_t) file_size ||
        header->translation_offset < sizeof(struct zh_pack_header) ||
        (header->translation_offset & 3) || (header->glyph_offset & 3) ||
        !header->translation_count || !header->glyph_count ||
        !zh_range_valid(header->translation_offset, header->translation_count,
                        sizeof(struct zh_translation), header->size) ||
        !zh_range_valid(header->glyph_offset, header->glyph_count,
                        sizeof(struct zh_glyph), header->size))
    {
        free(data);
        return;
    }

    uint32_t translation_end = header->translation_offset +
        header->translation_count * sizeof(struct zh_translation);
    uint32_t glyph_end = header->glyph_offset + header->glyph_count * sizeof(struct zh_glyph);
    if (header->glyph_offset < translation_end)
    {
        free(data);
        return;
    }

    const struct zh_translation *translations = (const void *) (data + header->translation_offset);
    for (uint32_t i = 0; i < header->translation_count; i++)
    {
        uint32_t english = translations[i].english_offset;
        uint32_t chinese = translations[i].chinese_offset;
        if (english < glyph_end || chinese < glyph_end ||
            english >= header->size || chinese >= header->size ||
            !zh_has_nul(data + english, header->size - english) ||
            !zh_has_nul(data + chinese, header->size - chinese) ||
            (i && strcmp((const char *) data + translations[i-1].english_offset,
                         (const char *) data + english) >= 0))
        {
            free(data);
            return;
        }
    }

    const struct zh_glyph *glyphs = (const void *) (data + header->glyph_offset);
    for (uint32_t i = 0; i < header->glyph_count; i++)
    {
        if (glyphs[i].advance > 12 || !glyphs[i].advance ||
            (i && glyphs[i-1].codepoint >= glyphs[i].codepoint))
        {
            free(data);
            return;
        }
    }

    zh_header = (const void *) data;
    zh_translations = (const void *) (data + header->translation_offset);
    zh_glyphs = (const void *) (data + header->glyph_offset);
    __asm__ volatile("" ::: "memory");
    zh_pack = data;
}

int rbf_language_available(void)
{
    return zh_pack != NULL;
}

/* Keep all menu identities, saved names and Lua lookups in English. */
const char *rbf_translate(const char *str)
{
    if (ml_language != 1 || !zh_pack || !str || !*str) return str;
    int lo = 0;
    int hi = zh_header->translation_count - 1;

    while (lo <= hi)
    {
        int mid = lo + (hi - lo) / 2;
        const char *english = (const char *) zh_pack + zh_translations[mid].english_offset;
        int cmp = strcmp(str, english);
        if (cmp == 0) return (const char *) zh_pack + zh_translations[mid].chinese_offset;
        if (cmp < 0) hi = mid - 1;
        else lo = mid + 1;
    }
    return str;
}

int rbf_use_utf8_renderer(const char *str)
{
    /* Leave ASCII and Canon single-byte icons on the original fast path. */
    if (ml_language != 1 || !zh_pack || !str) return 0;
    while (*str)
        if ((unsigned char) *str++ >= 0xc2 && ((unsigned char) *str & 0xc0) == 0x80) return 1;
    return 0;
}
