/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Host only. Emit native Y, Cb and Cr planes, no RGB conversion or resampling. */
#include <stdio.h>
#include <stdlib.h>
#include "jpeglib.h"

#define CHECK(a) do { if (!(a)) { fprintf(stderr, "invalid JPEG reference at line %d\n", __LINE__); return 2; } } while (0)
int main(int argc, char **argv)
{
    CHECK(argc == 2);
    const int n = atoi(argv[1]);
    CHECK(n == 8 || n == 4 || n == 3 || n == 2 || n == 1);
    struct jpeg_decompress_struct d = {0};
    struct jpeg_error_mgr err;
    d.err = jpeg_std_error(&err);
    jpeg_create_decompress(&d);
    jpeg_stdio_src(&d, stdin);
    CHECK(jpeg_read_header(&d, TRUE) == JPEG_HEADER_OK);
    CHECK(d.image_width == 5184 && d.image_height == 3456);
    CHECK(d.data_precision == 8 && !d.progressive_mode && !d.arith_code);
    CHECK(d.num_components == 3 && d.jpeg_color_space == JCS_YCbCr);
    d.raw_data_out = TRUE;
    d.do_fancy_upsampling = FALSE;
    d.dct_method = JDCT_ISLOW;
    d.scale_num = n;
    d.scale_denom = 8;
    CHECK(jpeg_start_decompress(&d));
    CHECK(d.output_width == 648u * n && d.output_height == 432u * n);
    JSAMPARRAY rows[3];
    JSAMPARRAY group[3];
    for (int c = 0; c < 3; c++) {
        jpeg_component_info *p = &d.comp_info[c];
        CHECK(p->h_samp_factor == (c == 0 ? 2 : 1) && p->v_samp_factor == 1);
        CHECK(p->DCT_v_scaled_size == n && p->DCT_h_scaled_size == n);
        CHECK(p->downsampled_width == d.output_width / (c ? 2 : 1));
        CHECK(p->downsampled_height == d.output_height);
        rows[c] = (*d.mem->alloc_sarray)((j_common_ptr)&d, JPOOL_IMAGE,
                                         p->downsampled_width, p->downsampled_height);
    }
    for (unsigned y = 0; y < d.output_height; y += n) {
        for (int c = 0; c < 3; c++) group[c] = rows[c] + y;
        CHECK(jpeg_read_raw_data(&d, group, n) == (unsigned)n);
    }
    CHECK(err.num_warnings == 0);
    for (int c = 0; c < 3; c++)
        for (unsigned y = 0; y < d.output_height; y++) {
            size_t w = d.comp_info[c].downsampled_width;
            CHECK(fwrite(rows[c][y], 1, w, stdout) == w);
        }
    CHECK(jpeg_finish_decompress(&d) && err.num_warnings == 0);
    jpeg_destroy_decompress(&d);
    CHECK(fflush(stdout) == 0);
    return 0;
}
