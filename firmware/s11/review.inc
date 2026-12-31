/* SPDX-License-Identifier: GPL-2.0-or-later
 * EOS 700D automatic still-image review. Included by lab.inc.
 * Only a worker can call this. Never change the display pointer, enter
 * playback, wait for a key, or write a file from the review path.
 */
enum {
    QR_LCD_W = 720, QR_LCD_H = 480, QR_PIXELS = QR_LCD_W / 2,
    QR_ROWS = QR_LCD_H / 2, QR_WORDS = QR_PIXELS * QR_LCD_H
};

/* DIGIC V uses full-range Rec.709, signed chroma and U Y0 V Y1.
 * Grade each 2x2 block once, retaining the four original luma samples'
 * local differences. The preview is approximate. The JPEG path processes
 * every pixel separately and does not use this shortcut. */
static inline int qr_clip(int x)
{
    return x < 0 ? 0 : x > 255 ? 255 : x;
}

static inline int qr_luma(uint32_t a, uint32_t b)
{
    return (((a >> 8) & 255) + (a >> 24) + ((b >> 8) & 255) + (b >> 24) + 2) >> 2;
}

static inline int qr_chroma(uint32_t a, uint32_t b)
{
    return ((int)(int8_t)a + (int)(int8_t)b + 1) >> 1;
}

static void qr_decode(const uint32_t *p, uint8_t *rgb)
{
    for (int x = 0; x < QR_PIXELS; ++x, ++p, rgb += 3)
    {
        uint32_t a = p[0], b = p[QR_PIXELS];
        int y = qr_luma(a, b);
        int u = qr_chroma(a, b), v = qr_chroma(a >> 16, b >> 16);
        rgb[0] = qr_clip(y + ((1608 * v + 512) >> 10));
        rgb[1] = qr_clip(y + ((-191 * u - 478 * v + 512) >> 10));
        rgb[2] = qr_clip(y + ((1900 * u + 512) >> 10));
    }
}

static void qr_encode(uint32_t *p, const uint8_t *rgb, int mono)
{
    for (int x = 0; x < QR_PIXELS; ++x, ++p, rgb += 3)
    {
        int r = rgb[0], g = rgb[1], b = rgb[2];
        int dy = ((218*r + 732*g + 74*b + 512) >> 10) - qr_luma(p[0], p[QR_PIXELS]);
        int du = ((-117*r - 395*g + 512*b + 512) >> 10) - qr_chroma(p[0], p[QR_PIXELS]);
        int dv = ((512*r - 465*g - 47*b + 512) >> 10) - qr_chroma(p[0] >> 16, p[QR_PIXELS] >> 16);
        for (int j = 0; j <= QR_PIXELS; j += QR_PIXELS)
        {
            uint32_t word = p[j];
            uint32_t u = mono ? 0 : (uint8_t)(qr_clip((int8_t)word + du + 128) - 128);
            uint32_t v = mono ? 0 : (uint8_t)(qr_clip((int8_t)(word >> 16) + dv + 128) - 128);
            uint32_t left = qr_clip((int)((word >> 8) & 255) + dy);
            uint32_t right = qr_clip((int)(word >> 24) + dy);
            p[j] = u | (left << 8) | (v << 16) | (right << 24);
        }
    }
}

static uintptr_t qr_page(void)
{
    /* Platform macro is a non-volatile lvalue updated by the display task. */
    return *(volatile __typeof__(YUV422_LV_BUFFER_DISPLAY_ADDR) *)&YUV422_LV_BUFFER_DISPLAY_ADDR;
}

static int qr_active(unsigned epoch, uintptr_t page)
{
    return lab_qr_valid(epoch) && DISPLAY_STATEOBJ && DISPLAY_IS_ON && qr_page() == page;
}

static int qr_layout_ok(unsigned epoch, uintptr_t page)
{
    /* get_lcd_422_buf() maps unknown addresses to buffer 3. Check the
     * actual page independently before trusting ML's vram_info. */
    if ((page != YUV422_LV_BUFFER_1 && page != YUV422_LV_BUFFER_2 &&
         page != YUV422_LV_BUFFER_3) || !qr_active(epoch, page)) return 0;
    struct vram_info *v = get_yuv422_vram();
    return v && v->vram == CACHEABLE(page) && v->width == QR_LCD_W &&
           v->height == QR_LCD_H && v->pitch == 2*QR_LCD_W && qr_active(epoch, page);
}

/* A display task may replace the image without switching buffers. Check
 * every word of the visible page again before committing the private frame. */
static uint32_t qr_digest(const volatile uint32_t *p)
{
    uint32_t h = 2166136261u;
    for (int i = 0; i < QR_WORDS; ++i) h = (h ^ p[i]) * 16777619u;
    return h;
}

static int qr_grade(uint32_t *copy, void *work, uint8_t *line, int mono,
                    unsigned epoch, uintptr_t page)
{
    int out = 0;
    for (int y = 0; out < QR_ROWS && y < 2*QR_ROWS; ++y)
    {
        if (!(y & 7) && !qr_active(epoch, page)) return 0;
        if (y < QR_ROWS) qr_decode(copy + y * QR_LCD_W, line);
        int produced = film_row(work, y < QR_ROWS ? line : NULL, line);
        if (produced < 0 || (!produced && y >= QR_ROWS)) return -1;
        if (produced) qr_encode(copy + out++ * QR_LCD_W, line, mono);
    }
    return out == QR_ROWS ? 1 : -1;
}

static int lab_review(unsigned id, unsigned epoch)
{
    if (!id || id > 10 || !lab_qr_valid(epoch)) return 0;
    msleep(220);
    uintptr_t page = qr_page();
    if (!qr_layout_ok(epoch, page)) return 0;
    unsigned bytes = film_workspace(QR_PIXELS, QR_ROWS);
    if (!bytes) return -1;
    void *lut = lab_load_lut(id);
    if (!lut) return -1;
    int result = -1;
    uint8_t *work = lab_alloc(bytes + 3*QR_PIXELS);
    uint32_t *copy = NULL;
    if (!work || !film_init(work, bytes, lut, FILM_BIN_SIZE, id, QR_PIXELS, QR_ROWS)) goto done;
    copy = lab_alloc(QR_WORDS * sizeof(*copy));
    if (!copy) goto done;
    result = 0;
    if (!qr_layout_ok(epoch, page)) goto done;
    /* Access the known DIGIC V LCD address via its uncached alias. */
    uint32_t *screen = UNCACHEABLE(page);
    memcpy(copy, screen, QR_WORDS * sizeof(*copy));
    uint32_t original = qr_digest(copy);
    int graded = qr_grade(copy, work, work + bytes, ((const uint8_t *)lut)[23], epoch, page);
    if (graded <= 0) { result = graded; goto done; }
    if (!qr_layout_ok(epoch, page) || qr_digest(screen) != original) goto done;
    for (int y = 0; y < QR_LCD_H; y += 8)
    {
        if (!qr_active(epoch, page)) goto done;
        memcpy(screen + y*QR_PIXELS, copy + y*QR_PIXELS, 8*QR_PIXELS*sizeof(*copy));
    }
    result = 1;
done:
    if (copy) free(copy);
    if (work) free(work);
    free(lut);
    return result;
}
