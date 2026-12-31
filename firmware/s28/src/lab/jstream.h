/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef STUDIO_700D_JSTREAM_H
#define STUDIO_700D_JSTREAM_H

/* 8-byte aligned, owned by the caller. No other allocation. On any error
 * discard the incomplete output and release the arena. Calls are synchronous.
 * The stream callbacks return byte counts. A short write aborts the image.
 * The input callback may return a short positive read; EOF/failed read <= 0.
 * Never pass the arena directly to a DMA device without handling its cache. */
/* 320 KiB for 700D 4:2:2 photos. For generic 4:4:4, 4:2:0 or large
 * metadata, opt in to the 512 KiB arena at js_open. */
#define JS_ARENA_BYTES (320u * 1024u)
#define JS_LARGE_ARENA_BYTES (512u * 1024u)
#define JS_PREVIEW_BYTES (64u * 1024u)
#define JS_CHUNK_BYTES 8192u
typedef int (*js_read_fn)(void *opaque, unsigned char *dst, unsigned max);
typedef int (*js_write_fn)(void *opaque, const unsigned char *src, unsigned len);

/* All functions return 1 on success, 0 on failure. Open reads the
 * header and configures both codecs. Writes only begin during js_write().
 * Each call processes exactly one width*3 RGB888 row. Delay writes if
 * necessary, but never call js_write more often than js_read. */
int js_open_pair(void *first,void *second,js_read_fn read,js_write_fn write,
                 void *opaque,unsigned *width,unsigned *height);
int js_open(void *arena, unsigned bytes, js_read_fn read, js_write_fn write,
            void *opaque, unsigned *width, unsigned *height);
/* Decode-only preview. Use JS_PREVIEW_BYTES, then js_read and js_finish.
 * Dimensions are rounded up after dividing the source size by eight. */
int js_preview_open(void *arena, unsigned bytes, js_read_fn read,
                    void *opaque, unsigned *width, unsigned *height);
/* Optional Canon EXIF thumbnail update. After js_open but before js_read,
 * read into a 160*120*3 RGB888 buffer. Apply the same film to these pixels,
 * then pass (arena, rgb, 160, 120, 480). No output callback during this step.
 * Returns 0 for missing/unsupported thumbnails or on error. */
int js_thumbnail_read(void *arena, unsigned char *rgb160x120);
int js_thumbnail(void *arena, const unsigned char *rgb, unsigned width,
                 unsigned height, unsigned stride);
int js_read(void *arena, unsigned char *rgb);
int js_write(void *arena, const unsigned char *rgb);
/* Call immediately after writing rows 8,16,...,3456 for full-size 4:2:2.
 * Success writes one 648-pixel RGB888 row (1944 bytes), exactly as the
 * reduced decoder would produce. Unsupported streams return 0. */
int js_screen(void *arena, unsigned char *rgb);
int js_finish(void *arena);

#endif
