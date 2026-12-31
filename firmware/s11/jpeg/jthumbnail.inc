/* SPDX-License-Identifier: GPL-2.0-or-later
 * EOS 700D little-endian EXIF thumbnail path. The saved marker is a private
 * copy in the decoder arena. Never relocate the IFDs or write to the input.
 */
#define TW 160u
#define TH 120u
struct thumb_slot {
    unsigned char *data, *length;
    unsigned capacity;
};

static unsigned get16(const unsigned char *p)
{
    return (unsigned)p[0] | ((unsigned)p[1] << 8);
}

static unsigned get32(const unsigned char *p)
{
    return get16(p) | (get16(p+2) << 16);
}

/* Validate the entire IFD and out-of-line payloads against a prefix limit,
 * including maker notes. No cast of potentially unaligned TIFF fields. */
static unsigned ifd_end(const unsigned char *t, unsigned off, unsigned limit)
{
    static const unsigned char sizes[] = {0,1,1,2,4,8,1,1,2,4,8,4,8};
    if (off < 8 || off > limit || limit-off < 6) return 0;
    unsigned count = get16(t+off), prior = 0;
    if (count > (limit-off-6)/12) return 0;
    for (unsigned i=0; i<count; i++) {
        const unsigned char *p = t + off + 2 + i*12;
        unsigned tag = get16(p), type = get16(p+2);
        unsigned n = get32(p+4), pos = get32(p+8);
        if (i && tag <= prior) return 0;
        prior = tag;
        if (!type || type >= sizeof(sizes) || !n || n > limit/sizes[type]) return 0;
        unsigned len = n*sizes[type];
        if (len > 4 && (pos < 8 || pos > limit || len > limit-pos)) return 0;
    }
    return off+2+count*12;
}

/* An offset is returned only for a LONG[1]. Call after ifd_end succeeded. */
static unsigned char *ifd_long(unsigned char *t, unsigned off, unsigned tag)
{
    unsigned n = get16(t+off);
    for (unsigned i=0; i<n; i++) {
        unsigned char *p = t+off+2+12*i;
        if (get16(p)==tag && get16(p+2)==4 && get32(p+4)==1) return p+8;
    }
    return NULL;
}

static int final_ifd(const unsigned char *t, unsigned off, unsigned limit)
{
    unsigned end = ifd_end(t, off, limit);
    return end && !get32(t+end);
}

static int find_thumb(struct js_state *s, struct thumb_slot *slot)
{
    jpeg_saved_marker_ptr m = s->d.marker_list;
    if (!m || m->marker != JPEG_APP0+1 || m->data_length < 20 ||
        m->data_length != m->original_length ||
        memcmp(m->data, "Exif\0\0II\x2a\0", 10)) return 0;
    unsigned char *t = m->data+6;
    unsigned len = m->data_length-6;
    unsigned main = get32(t+4), end = ifd_end(t, main, len);
    if (!end) return 0;
    unsigned ifd1 = get32(t+end);
    if (!ifd1 || ifd1 >= len || !ifd_end(t, main, ifd1)) return 0;
    /* All auxiliary IFDs and values must end before IFD1. */
    unsigned char *ex = ifd_long(t, main, 0x8769);
    unsigned char *gps = ifd_long(t, main, 0x8825);
    if (!ex || !final_ifd(t, get32(ex), ifd1) ||
        (gps && !final_ifd(t, get32(gps), ifd1))) return 0;
    unsigned char *interop = ifd_long(t, get32(ex), 0xa005);
    if (interop && !final_ifd(t, get32(interop), ifd1)) return 0;

    end = ifd_end(t, ifd1, len);
    if (!end || get32(t+end) || get16(t+ifd1) != 6 ||
        get16(t+ifd1+2) != 0x103 || get16(t+ifd1+4) != 3 ||
        get32(t+ifd1+6) != 1 || get16(t+ifd1+10) != 6) return 0;
    unsigned char *pos = ifd_long(t, ifd1, 0x201);
    unsigned char *size = ifd_long(t, ifd1, 0x202);
    if (!pos || !size) return 0;
    unsigned off = get32(pos), count = get32(size);
    if (off > len || !ifd_end(t, ifd1, off) || count < 256 ||
        count > len-off || t[off] != 0xff || t[off+1] != 0xd8 ||
        t[off+count-2] != 0xff || t[off+count-1] != 0xd9) return 0;
    /* Canon stores the thumbnail last, followed by 0..3 padding bytes.
     * Our own shorter replacement may have additional zero-filled slack. */
    for (unsigned i=off+count; i+3 < len; i++) if (t[i]) return 0;
    slot->data = t+off;
    slot->length = size;
    slot->capacity = count;
    return 1;
}

static boolean thumb_eof(j_decompress_ptr d) { stop(d->client_data); }
static boolean thumb_full(j_compress_ptr c) { stop(c->client_data); }
static void thumb_noop(j_compress_ptr c) { (void)c; }

/* Scratch allocations are made after the live full-image decoder and
 * encoder configurations. Rewind only after the temporary codec is done. */
static void rewind_thumb(struct js_state *s, unsigned char *mark)
{
    s->remaining += (unsigned)(s->next-mark);
    s->next = mark;
}

int js_thumbnail_read(void *arena, unsigned char *rgb)
{
    struct js_state *s = arena;
    struct thumb_slot slot;
    if (!s || s->active != JS_ACTIVE || !s->write ||
        s->d.output_scanline || !rgb || !find_thumb(s, &slot)) return 0;
    if (__builtin_setjmp(s->escape)) return 0;
    unsigned char *mark = s->next;
    j_decompress_ptr d = take((j_common_ptr)&s->d, 0, sizeof(*d));
    d->err = &s->errors;
    d->client_data = s;
    jpeg_create_decompress(d);
    struct jpeg_source_mgr source = {
        .next_input_byte = slot.data, .bytes_in_buffer = slot.capacity,
        .init_source = src_noop, .fill_input_buffer = thumb_eof,
        .skip_input_data = skip, .resync_to_restart = jpeg_resync_to_restart,
        .term_source = src_noop,
    };
    d->src = &source;
    if (jpeg_read_header(d, TRUE) != JPEG_HEADER_OK ||
        d->image_width != TW || d->image_height != TH ||
        !d->is_baseline || d->data_precision != 8 ||
        d->num_components != 3 || d->comps_in_scan != 3 ||
        d->jpeg_color_space != JCS_YCbCr) stop(s);
    for (unsigned i=0; i<3; i++)
        if (d->comp_info[i].h_samp_factor != (i ? 1 : 2) ||
            d->comp_info[i].v_samp_factor != 1) stop(s);
    d->out_color_space = JCS_RGB;
    d->do_fancy_upsampling = FALSE;
    if (!jpeg_start_decompress(d) || d->output_components != 3 ||
        d->output_width != TW || d->output_height != TH) stop(s);
    for (unsigned i=0; i<TH; i++, rgb+=3*TW) {
        JSAMPROW row = rgb;
        if (jpeg_read_scanlines(d, &row, 1) != 1) stop(s);
    }
    if (!jpeg_finish_decompress(d)) stop(s);
    rewind_thumb(s, mark);
    s->thumb_valid = 1;
    return 1;
}

static int try_thumb(struct js_state *s, struct thumb_slot *slot,
                     const unsigned char *rgb, unsigned stride, int quality)
{
    if (__builtin_setjmp(s->escape)) return 0;
    j_compress_ptr c = take((j_common_ptr)&s->c, 0, sizeof(*c));
    c->err = &s->errors;
    c->client_data = s;
    jpeg_create_compress(c);
    unsigned cap = slot->capacity + 1;
    unsigned char *buf = take((j_common_ptr)c, 0, cap);
    struct jpeg_destination_mgr dest = {
        .next_output_byte = buf, .free_in_buffer = cap,
        .init_destination = thumb_noop, .empty_output_buffer = thumb_full,
        .term_destination = thumb_noop,
    };
    c->dest = &dest;
    c->image_width = TW;
    c->image_height = TH;
    c->input_components = 3;
    c->in_color_space = JCS_RGB;
    jpeg_set_defaults(c);
    jpeg_set_quality(c, quality, TRUE);
    c->comp_info[0].h_samp_factor = 2;
    c->comp_info[0].v_samp_factor = 1;
    c->do_fancy_downsampling = FALSE;
    c->write_JFIF_header = FALSE;
    jpeg_start_compress(c, TRUE);
    for (unsigned i=0; i<TH; i++) {
        JSAMPROW row = (JSAMPROW)(rgb+i*stride);
        if (jpeg_write_scanlines(c, &row, 1) != 1) stop(s);
    }
    jpeg_finish_compress(c);
    unsigned used = cap-(unsigned)dest.free_in_buffer;
    if (used > slot->capacity || used < 4) stop(s);
    /* Commit only after the complete JPEG fits in the original extent. */
    memcpy(slot->data, buf, used);
    memset(slot->data+used, 0, slot->capacity-used);
    for (int i=0; i<4; i++) slot->length[i] = (unsigned char)(used>>(8*i));
    return 1;
}

int js_thumbnail(void *arena, const unsigned char *rgb, unsigned width,
                 unsigned height, unsigned stride)
{
    struct js_state *s = arena;
    struct thumb_slot slot;
    if (!s || s->active != JS_ACTIVE || !s->write || !s->thumb_valid ||
        s->d.output_scanline || !rgb || width != TW || height != TH ||
        stride < 3*TW || stride > 3*MAX_DIM || !find_thumb(s, &slot)) return 0;
    unsigned char *mark = s->next;
    static const unsigned char levels[] = {95,90,84,75,65,50};
    s->thumb_valid = 0;
    for (unsigned i=0; i<sizeof(levels); i++) {
        int ok = try_thumb(s, &slot, rgb, stride, levels[i]);
        rewind_thumb(s, mark);
        if (ok) {
            s->active = JS_ACTIVE;
            return 1;
        }
    }
    s->active = 0;
    return 0;
}
