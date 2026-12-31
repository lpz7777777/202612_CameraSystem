/* SPDX-License-Identifier: GPL-2.0-or-later
 * Send simulated 5184x8 payloads and a host oracle to the offline ARM runner.
 */
#define main other_main
#include "full.c"
#undef main

int main(int argc,char **argv){
    assert(argc==3);
    FILE *f=fopen(argv[1],"rb");assert(f);
    int unity=atoi(argv[2]);
    assert(unity==0 || unity==1);
    for(int k=0;k<64;k++)one[k]=1;
    for(int y=0;y<H;y++){
        u8 row[2*W];assert(fread(row,1,sizeof(row),f)==sizeof(row));
        for(int i=0;i<W;i+=2) {
            int k=y*W+i;
            src[k]=row[2*i+1];src[k+1]=row[2*i+3];
            src[W*H+k/2]=row[2*i]^128;src[W*H*3/2+k/2]=row[2*i+2]^128;
        }
    }
    assert(fgetc(f)==EOF && !ferror(f));fclose(f);
    struct bands39 s;count=0;
    assert(begin39(&s,W,append,NULL));
    for(int y=0;y<H;y+=8){
        struct blob j=compress_band(0,y,W,8,unity,0);
        unsigned n=j.n-sizeof(header)-4;
        const u8 *scan=j.p+sizeof(header)+2;
        assert(piece39(&s,y/8,scan,n,unity));
        assert(fwrite(&n,1,4,stdout)==4 && fwrite(scan,1,n,stdout)==n);
        free(j.p);
    }
    assert(end39(&s));
    assert(fwrite(dest,1,count,stdout)==count);
    return 0;
}
