/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host-only address/UB sanitizer harness. No image output or media access. */
#include "color.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(void)
{
    static const unsigned dimensions[][2] = {
        {1,1}, {1,3}, {2,31}, {17,2}, {17,257}, {1364,145}, {1365,145},
        {2924,145}, {2925,145}, {5,5184}, {5183,99}, {5184,3456}
    };
    uint8_t *bin=malloc(FILM_BIN_SIZE);
    FILE *fp=fopen("pack/09.BIN","rb");
    assert(fp && bin && fread(bin,1,FILM_BIN_SIZE,fp)==FILM_BIN_SIZE);
    fclose(fp);
    uint32_t random=909;
    for (unsigned i=0;i<sizeof(dimensions)/sizeof(dimensions[0]);++i)
    {
        unsigned w=dimensions[i][0],h=dimensions[i][1],n=film_workspace(w,h);
        uint8_t *mem=malloc(n+4), *row=malloc(3*w);
        assert(n && n<=1048576 && mem && row);
        memset(mem,0xa5,n+4);
        assert(film_init(mem+4,n,bin,FILM_BIN_SIZE,9,w,h));
        unsigned out=0;
        for (unsigned y=0;out<h && y<2*h;++y)
        {
            if (y<h)
                for (unsigned x=0;x<3*w;++x)
                {
                    random=random*1664525u+1013904223u;
                    row[x]=y%29==0 ? 255 : y%31==0 ? 0 : random>>24;
                }
            int status=film_row(mem+4,y<h ? row : NULL,row);
            assert(status==0 || status==1);
            out+=status;
        }
        assert(out==h);
        free(mem);
        free(row);
    }
    free(bin);
    puts("Host ASan/UBSan OK up to 5184 x 3456");
    return 0;
}
