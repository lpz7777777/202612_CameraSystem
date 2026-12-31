/* SPDX-License-Identifier: GPL-2.0-or-later
 * Unicorn basic blocks contain fixed-width ARM instructions in this build.
 * The Thumb state is not used. C keeps block tracing out of Python's hot path.
 */
#include <stdint.h>
void count(void *uc, uint64_t address, uint32_t bytes, uint64_t *totals)
{
    (void)uc;
    if (address >= 0x10000 && address < 0x80000)
        *totals += bytes / 4;
}
