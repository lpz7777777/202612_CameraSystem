/* SPDX-License-Identifier: GPL-2.0-or-later
 * Sum guest ARM instruction slots, not cycles. The C callback avoids a
 * Python invocation for each emulated block. A32 instructions are 4 B.
 */
#include <stdint.h>
void count(void *uc,uint64_t pc,uint32_t bytes,uint64_t *stats) {
    (void)uc;
    if (pc>=0x10000 && pc<0x80000) {
        stats[0]+=bytes/4;
        if (pc>=stats[2] && pc<stats[3]) stats[1]+=bytes/4;
        if (pc>=stats[5] && pc<stats[6]) stats[4]+=bytes/4;
        if (pc>=stats[8] && pc<stats[9]) stats[7]+=bytes/4;
    }
}
