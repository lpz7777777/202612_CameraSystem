/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host-only coefficient-domain reference. No IDCT or requantization.
 * libjpeg may allocate a full coefficient array here. Not for the camera.
 */
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include "jpeglib.h"

size_t transcode(const unsigned char *p, size_t n, unsigned ri, unsigned char **output)
{
    struct jpeg_decompress_struct d;
    struct jpeg_compress_struct c;
    struct jpeg_error_mgr de,ce;
    if (ri>65535) return 0;
    d.err=jpeg_std_error(&de);
    c.err=jpeg_std_error(&ce);
    jpeg_create_decompress(&d);
    jpeg_mem_src(&d,p,n);
    if (jpeg_read_header(&d,TRUE)!=JPEG_HEADER_OK || d.image_width!=5184 ||
        d.image_height!=3456 || !d.is_baseline || d.num_components!=3) abort();
    jvirt_barray_ptr *coef=jpeg_read_coefficients(&d);
    if (!coef) abort();
    jpeg_create_compress(&c);
    *output=NULL;
    size_t bytes=0;
    jpeg_mem_dest(&c,output,&bytes);
    jpeg_copy_critical_parameters(&d,&c);
    c.write_JFIF_header=FALSE;
    c.write_Adobe_marker=FALSE;
    c.optimize_coding=FALSE;
    c.restart_interval=ri;
    jpeg_write_coefficients(&c,coef);
    jpeg_finish_compress(&c);
    jpeg_destroy_compress(&c);
    if (!jpeg_finish_decompress(&d)) abort();
    jpeg_destroy_decompress(&d);
    return de.num_warnings || ce.num_warnings ? 0 : bytes;
}
