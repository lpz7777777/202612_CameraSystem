/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Host only. IJG 10 encodes a simulated 160x120 UYVY frame using raw planes.
   All quantizers are 1 for the constant 8x8 tiles in the reference chart.
   This is an independent reference, not the emulator's DIGIC JPEG unit. */
#include <stdio.h>
#include <stdlib.h>
#include "jpeglib.h"

int main(void)
{
    struct jpeg_compress_struct c = {0};
    struct jpeg_error_mgr err;
    c.err = jpeg_std_error(&err);
    jpeg_create_compress(&c);
    jpeg_stdio_dest(&c, stdout);
    c.image_width = 160;
    c.image_height = 120;
    c.input_components = 3;
    c.in_color_space = JCS_YCbCr;
    jpeg_set_defaults(&c);
    jpeg_set_quality(&c, 100, TRUE);
    c.write_JFIF_header = FALSE;
    c.write_Adobe_marker = FALSE;
    c.raw_data_in = TRUE;
    c.comp_info[0].h_samp_factor = 2;
    c.comp_info[0].v_samp_factor = 1;
    jpeg_start_compress(&c, TRUE);
    JSAMPARRAY group[3];
    for (int j=0; j<3; ++j)
        group[j] = (*c.mem->alloc_sarray)((j_common_ptr)&c, JPOOL_IMAGE, j ? 80 : 160, 8);

    for (int i=0; i<15; ++i) {
        for (int y=0; y<8; ++y) {
            unsigned char packed[320];
            if (fread(packed, 1, sizeof packed, stdin) != sizeof packed) return 2;
            for (int x=0; x<80; ++x) {
                group[0][y][2*x] = packed[4*x+1];
                group[0][y][2*x+1] = packed[4*x+3];
                group[1][y][x] = packed[4*x]^128;
                group[2][y][x] = packed[4*x+2]^128;
            }
        }
        if (jpeg_write_raw_data(&c, group, 8) != 8) return 3;
    }
    if (fgetc(stdin) != EOF) return 4;
    jpeg_finish_compress(&c);
    jpeg_destroy_compress(&c);
    return err.num_warnings || fflush(stdout);
}
