/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host check comparing S16 and S19, including every possible channel pair
 * and the extreme gain/offset range. No camera or SD access. */
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define slv_map old_map
#define slv_prepare old_prepare
#define slv_line old_line
#include "../s16/live/row.h"
#undef slv_map
#undef slv_prepare
#undef slv_line
#undef STUDIO_LV_ROW_H
#include "row.h"

static void check(uint8_t *t)
{
    struct old_map old;
    struct slv_map now;
    old_prepare(&old,t);
    slv_prepare(&now,t);
    uint32_t input[360],ref[360],test[722];
    for (unsigned y=0;y<256;y++)
    {
        for (unsigned i=0;i<360;i++)
        {
            unsigned a=i<256?y:i-256;
            unsigned b=i<256?y:(255-y);
            input[i]=(i&255) | a<<8 | (255-(i&255))<<16 | b<<24;
        }
        old_line(input,ref,&old);
        for (unsigned stride=1;stride<=2;stride++)
        {
            memset(test,0x55,sizeof(test));
            slv_line(input,test+1,&now,stride);
            assert(!memcmp(test+1,ref,sizeof(ref)));
            if (stride==2) assert(!memcmp(test+361,ref,sizeof(ref)));
            for (unsigned j=360*stride+1;j<722;j++) assert(test[j]==0x55555555u);
            assert(test[0]==0x55555555u);
        }
    }
}

int main(void)
{
    uint8_t table[769];
    FILE *f=fopen("firmware/s10/experiments/looks.bin","rb");
    assert(f);
    for (int i=0;i<10;i++)
    {
        assert(fread(table,1,sizeof(table),f)==sizeof(table));
        check(table);
    }
    assert(fgetc(f)==EOF);
    fclose(f);
    for (int k=0;k<256;k++)
    {
        for (int i=0;i<256;i++)
        {
            table[i]=i;
            table[256+i]=i&1?128:127;
            table[512+i]=i&1?127:128;
        }
        table[768]=k;
        check(table);
    }
    puts("PASS 10 shipping tables and 256 gain extremes, single and doubled rows, guard words");
    return 0;
}
