/* SPDX-License-Identifier: GPL-2.0-or-later
 * Independent host path. Keep full width and height in all LUT contexts.
 */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "color.h"

extern void s35_setup(void);
extern void s35_fast_unpack(const unsigned char *,unsigned char *,unsigned);
extern void s35_pack(const unsigned char *,unsigned char *,unsigned);

enum { W=5184, H=3456, INPUT=56, LINES=8, LOOK=43 };
static unsigned char packed[INPUT][2*W],rgb[3*W],render[3*W],row[2*W];
static uint32_t lut[(FILM_BIN_SIZE+3)/4];

static void read_all(const char *path,void *out,unsigned size) {
    FILE *f=fopen(path,"rb");assert(f && fread(out,1,size,f)==size);
    assert(fgetc(f)==EOF && !ferror(f));fclose(f);
}

int main(int argc,char **argv) {
    assert(argc==12);
    read_all(argv[1],packed,sizeof(packed));
    unsigned n=film_workspace(W,H);
    assert(n>0 && n<4*1024*1024);
    s35_setup();
    for(unsigned i=1;i<=10;i++){
        void *ctx=calloc(1,n);assert(ctx);
        read_all(argv[i+1],lut,FILM_BIN_SIZE);
        assert(film_init(ctx,n,lut,FILM_BIN_SIZE,i,W,H)==1);
        int count=0;
        for(unsigned y=0;y<LOOK+LINES;y++){
            s35_fast_unpack(packed[y],rgb,W);
            int have=film_row(ctx,rgb,render);
            if(have!=(y>=LOOK)){
                fprintf(stderr,"LUT %u input index %u returned %d\n",i,y,have);
                return 3;
            }
            if(have){
                s35_pack(render,row,W);
                assert(fwrite(row,1,sizeof(row),stdout)==sizeof(row));
                count++;
            }
        }
        assert(count==LINES);
        free(ctx);
    }
    return 0;
}
