/* SPDX-License-Identifier: GPL-2.0-or-later
 * Private, cached storage held until power-off.  This is not a DMA pool.
 * Property registration and monitor callbacks must keep stable addresses.
 * The dimensions and native types are the upstream ones for 700D.115. */
#ifndef STUDIO_S28_RAM_H
#define STUDIO_S28_RAM_H
#include "property.h"

struct memcheck_entry
{
    unsigned int ptr;
    const char *file;
    uint16_t failed;
    uint16_t line;
    const char *task_name;
};

struct studio_tables {
    struct memcheck_entry checks[256];
    uint16_t totals[1024];
    struct prop_handler handlers[256];
    unsigned ids[256];
    int weights[256];
    uint16_t peak_x[960];
    int16_t squeeze_y[480];
    int16_t scale_x[960];
    int16_t zoom_x[720];
    int luma[256];
    uint16_t luma_count[256];
    uint8_t luma_hi[256];
    uint8_t luma_lo[256];
    char map[720];
};
extern struct studio_tables *studio_tables;

#endif
