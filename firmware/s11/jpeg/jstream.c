/* SPDX-License-Identifier: GPL-2.0-or-later
 * Single-image, single-scan IJG adapter. Local state only. The codecs run
 * sequentially and share a bounded arena, but not a scanline counter.
 */
#include "jstream.h"
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>       /* FILE type for IJG declarations only */
#include <string.h>
#include "jpeglib.h"

#define JS_ACTIVE 0x53545231u
#define MAX_DIM 5184u
#define MAX_PIXELS (5184u * 3456u)

struct js_state {
    unsigned active, remaining, thumb_valid;
    unsigned char *next;
    js_read_fn read;
    js_write_fn write;
    void *opaque;
    intptr_t escape[5]; /* GCC builtin setjmp buffer, 5 machine words */
    struct jpeg_decompress_struct d;
    struct jpeg_compress_struct c;
    struct jpeg_error_mgr errors;
    struct jpeg_source_mgr source;
    struct jpeg_destination_mgr dest;
    struct jpeg_memory_mgr memory;
    unsigned char input[JS_CHUNK_BYTES];
    unsigned char output[JS_CHUNK_BYTES];
};

static __attribute__((noreturn,noinline)) void stop(struct js_state *s)
{
    s->active = 0;
    __builtin_longjmp(s->escape, 1);
}

static void failure(j_common_ptr obj) { stop(obj->client_data); }

/* IJG v10 still references these initializers with arithmetic disabled.
 * This adapter rejects arithmetic-coded files before starting the scan. */
void jinit_arith_encoder(j_compress_ptr c) { stop(c->client_data); }
void jinit_arith_decoder(j_decompress_ptr d) { stop(d->client_data); }

static void message(j_common_ptr obj, int level)
{
    /* A corrupt scan, missing restart or broken table is not a success. */
    if (level < 0) failure(obj);
}

static void noop(j_common_ptr obj) { (void)obj; }
static void reset_pool(j_common_ptr obj, int pool) { (void)obj; (void)pool; }

/* No external heap, no backing store, no reused permanent pools. */
static void *take(j_common_ptr obj, int pool, size_t n)
{
    (void)pool;
    struct js_state *s = obj->client_data;
    if (!n || n > s->remaining) stop(s);
    unsigned rounded = ((unsigned)n + 7u) & ~7u;
    if (rounded > s->remaining) stop(s);
    void *p = s->next;
    s->next += rounded;
    s->remaining -= rounded;
    return p;
}

static JSAMPARRAY samples(j_common_ptr obj, int pool, JDIMENSION width, JDIMENSION rows)
{
    if (rows > 64u || width > MAX_DIM + 32u) failure(obj);
    JSAMPARRAY a = take(obj, pool, rows * sizeof(*a));
    for (JDIMENSION y = 0; y < rows; y++)
        a[y] = take(obj, pool, width * sizeof(**a));
    return a;
}

static JBLOCKARRAY blocks(j_common_ptr obj, int pool, JDIMENSION width, JDIMENSION rows)
{
    if (rows > 64u || width > MAX_DIM / 8u + 16u) failure(obj);
    JBLOCKARRAY a = take(obj, pool, rows * sizeof(*a));
    for (JDIMENSION y = 0; y < rows; y++)
        a[y] = take(obj, pool, width * sizeof(**a));
    return a;
}

#define REJECT_ARRAY(kind, type) \
static jvirt_##kind##_ptr reject_##kind(j_common_ptr o, int p, boolean z, \
    JDIMENSION w, JDIMENSION h, JDIMENSION n) { stop(o->client_data); } \
static type access_##kind(j_common_ptr o, jvirt_##kind##_ptr ptr, \
    JDIMENSION start, JDIMENSION n, boolean rw) { stop(o->client_data); }
REJECT_ARRAY(sarray, JSAMPARRAY)
REJECT_ARRAY(barray, JBLOCKARRAY)

void jinit_memory_mgr(j_common_ptr obj)
{
    struct js_state *s = obj->client_data;
    obj->mem = &s->memory;
}

static void src_noop(j_decompress_ptr d) { (void)d; }

static boolean refill(j_decompress_ptr d)
{
    struct js_state *s = d->client_data;
    int n = s->read(s->opaque, s->input, JS_CHUNK_BYTES);
    if (n <= 0 || (unsigned)n > JS_CHUNK_BYTES) stop(s);
    s->source.next_input_byte = s->input;
    s->source.bytes_in_buffer = (unsigned)n;
    return TRUE;
}

static void skip(j_decompress_ptr d, long count)
{
    if (count <= 0) return;
    while ((unsigned long)count > d->src->bytes_in_buffer) {
        count -= (long)d->src->bytes_in_buffer;
        d->src->fill_input_buffer(d);
    }
    d->src->bytes_in_buffer -= count;
    d->src->next_input_byte += count;
}

static void start_buffer(j_compress_ptr c)
{
    struct js_state *s = c->client_data;
    s->dest.next_output_byte = s->output;
    s->dest.free_in_buffer = JS_CHUNK_BYTES;
}

static void flush(j_compress_ptr c)
{
    struct js_state *s = c->client_data;
    int n = (int)(JS_CHUNK_BYTES - s->dest.free_in_buffer);
    if (n && s->write(s->opaque, s->output, (unsigned)n) != n) stop(s);
}

static boolean drain(j_compress_ptr c)
{
    /* Huffman encoder keeps its own free_in_buffer until the MCU ends. */
    c->dest->free_in_buffer = 0;
    flush(c);
    start_buffer(c);
    return TRUE;
}

static void prepare(struct js_state *s)
{
    struct jpeg_decompress_struct *d = &s->d;
    struct jpeg_compress_struct *c = &s->c;
    s->memory.alloc_small = take;
    s->memory.alloc_large = take;
    s->memory.alloc_sarray = samples;
    s->memory.alloc_barray = blocks;
    s->memory.request_virt_sarray = reject_sarray;
    s->memory.request_virt_barray = reject_barray;
    s->memory.access_virt_sarray = access_sarray;
    s->memory.access_virt_barray = access_barray;
    s->memory.realize_virt_arrays = noop;
    s->memory.free_pool = reset_pool;
    s->memory.self_destruct = noop;
    s->memory.max_alloc_chunk = s->remaining;
    s->memory.max_memory_to_use = s->remaining;
    s->errors.error_exit = failure;
    s->errors.emit_message = message;
    s->errors.reset_error_mgr = noop;
    s->errors.output_message = noop;
    d->err = c->err = &s->errors;
    d->client_data = c->client_data = s;
    jpeg_create_decompress(d);
    s->source.init_source = src_noop;
    s->source.fill_input_buffer = refill;
    s->source.skip_input_data = skip;
    s->source.term_source = src_noop;
    s->source.resync_to_restart = jpeg_resync_to_restart;
    d->src = &s->source;
    if (s->write) {
        jpeg_save_markers(d, JPEG_APP0+1, 0xffff);
        jpeg_save_markers(d, JPEG_APP0+2, 0xffff);
    }
    if (jpeg_read_header(d, TRUE) != JPEG_HEADER_OK ||
        !d->image_width || !d->image_height ||
        d->image_width > MAX_DIM || d->image_height > MAX_DIM ||
        d->image_width * d->image_height > MAX_PIXELS ||
        !d->is_baseline || d->progressive_mode || d->arith_code ||
        d->data_precision != 8 || d->num_components != 3 ||
        d->comps_in_scan != 3 || d->jpeg_color_space != JCS_YCbCr)
        stop(s);
    for (unsigned i = 0; i < 3; i++) {
        int h = d->comp_info[i].h_samp_factor;
        int v = d->comp_info[i].v_samp_factor;
        if (i ? (h != 1 || v != 1) : ((h != 1 && h != 2) || v < 1 || v > h))
            stop(s);
    }
    d->out_color_space = JCS_RGB;
    d->dct_method = JDCT_ISLOW;
    d->do_fancy_upsampling = FALSE;
    unsigned divisor = s->write ? 1u : 8u;
    d->scale_num = 1;
    d->scale_denom = divisor;
    if (!jpeg_start_decompress(d) ||
        d->output_width != (d->image_width + divisor - 1u) / divisor ||
        d->output_height != (d->image_height + divisor - 1u) / divisor ||
        d->output_components != 3) stop(s);
    if (!s->write) return;

    jpeg_create_compress(c);
    s->dest.init_destination = start_buffer;
    s->dest.empty_output_buffer = drain;
    s->dest.term_destination = flush;
    c->dest = &s->dest;
    c->image_width = d->image_width;
    c->image_height = d->image_height;
    c->input_components = 3;
    c->in_color_space = JCS_RGB;
    jpeg_set_defaults(c);
    jpeg_set_quality(c, 95, TRUE);
    c->comp_info[0].h_samp_factor = d->comp_info[0].h_samp_factor;
    c->comp_info[0].v_samp_factor = d->comp_info[0].v_samp_factor;
    c->dct_method = JDCT_ISLOW;
    c->do_fancy_downsampling = FALSE;
    c->density_unit = d->density_unit;
    c->X_density = d->X_density;
    c->Y_density = d->Y_density;
    c->optimize_coding = FALSE;
    /* Exif files expect APP1 immediately after SOI. */
    c->write_JFIF_header = d->saw_JFIF_marker;
    c->write_Adobe_marker = FALSE;
}

/* Keep EXIF, XMP, ICC, with an optional in-place EXIF thumbnail update.
 * Do not copy unrelated MPF or vendor APP2 offsets into another file. */
static void start_output(struct js_state *s)
{
    jpeg_start_compress(&s->c, TRUE);
    for (jpeg_saved_marker_ptr p = s->d.marker_list; p; p = p->next) {
        if (p->original_length != p->data_length) stop(s);
        if (p->marker == JPEG_APP0+1 || (p->marker == JPEG_APP0+2 &&
            p->data_length >= 14 && !memcmp(p->data, "ICC_PROFILE", 12)))
            jpeg_write_marker(&s->c, p->marker, p->data, p->data_length);
    }
}

static int begin(void *arena, unsigned bytes, js_read_fn read, js_write_fn write,
                 void *opaque, unsigned *width, unsigned *height)
{
    struct js_state *s = arena;
    unsigned offset = (sizeof(*s)+7u) & ~7u;
    unsigned requested = write ? JS_ARENA_BYTES : JS_PREVIEW_BYTES;
    if (!s || ((uintptr_t)s & 7u) || bytes < requested ||
        !read || !width || !height) return 0;
    memset(s, 0, sizeof(*s));
    s->next = (unsigned char *)s + offset;
    s->remaining = requested - offset;
    s->read = read;
    s->write = write;
    s->opaque = opaque;
    if (__builtin_setjmp(s->escape)) return 0;
    prepare(s);
    *width = s->d.output_width;
    *height = s->d.output_height;
    s->active = JS_ACTIVE;
    return 1;
}

int js_open(void *arena, unsigned bytes, js_read_fn read, js_write_fn write,
            void *opaque, unsigned *width, unsigned *height)
{
    return write ? begin(arena, bytes, read, write, opaque, width, height) : 0;
}

int js_preview_open(void *arena, unsigned bytes, js_read_fn read,
                    void *opaque, unsigned *width, unsigned *height)
{
    return begin(arena, bytes, read, NULL, opaque, width, height);
}

#include "jthumbnail.inc"

int js_read(void *arena, unsigned char *rgb)
{
    struct js_state *s = arena;
    if (!s || s->active != JS_ACTIVE) return 0;
    if (__builtin_setjmp(s->escape)) return 0;
    if (!rgb || s->d.output_scanline >= s->d.output_height ||
        jpeg_read_scanlines(&s->d, &rgb, 1) != 1) stop(s);
    return 1;
}

int js_write(void *arena, const unsigned char *rgb)
{
    struct js_state *s = arena;
    if (!s || s->active != JS_ACTIVE) return 0;
    if (__builtin_setjmp(s->escape)) return 0;
    if (!s->write || !rgb || s->c.next_scanline >= s->d.output_scanline) stop(s);
    if (!s->c.next_scanline) start_output(s);
    JSAMPROW row = (JSAMPROW)rgb;
    if (jpeg_write_scanlines(&s->c, &row, 1) != 1) stop(s);
    return 1;
}

int js_finish(void *arena)
{
    struct js_state *s = arena;
    if (!s || s->active != JS_ACTIVE) return 0;
    if (__builtin_setjmp(s->escape)) return 0;
    if (s->c.next_scanline != s->c.image_height || !jpeg_finish_decompress(&s->d))
        stop(s);
    if (s->write) jpeg_finish_compress(&s->c);
    s->active = 0;
    return 1;
}

#ifdef JS_MEASURE
unsigned js_used(const void *arena)
{
    const struct js_state *s = arena;
    return (s->write ? JS_ARENA_BYTES : JS_PREVIEW_BYTES) - s->remaining;
}
#endif
