// SPDX-License-Identifier: GPL-2.0-or-later
#include <stdint.h>
void count(void *uc,uint64_t addr,uint32_t bytes,uint64_t *slots){
    (void)uc;
    if(addr>=0x10000 && addr<0x80000){
        for (uint32_t n=0;n<bytes/4;++n) slots[(addr>>2)+n]++;
    }
}