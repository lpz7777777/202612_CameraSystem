/* GPL-2.0-or-later. Test every byte triple in each pair position. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
void s35_setup(void);
#define DECL(name) void name(const unsigned char *,unsigned char *,unsigned);
DECL(s35_pack)
DECL(s35_unpack)
DECL(s35_fast_pack)
DECL(s35_fast_unpack)
int main(void) {
    s35_setup();
    unsigned char src[512*3],a[512*3],b[512*3];
    for(int i=0;i<256;i++)for(int j=0;j<256;j++) {
        for(int k=0;k<256;k++) {
            src[4*k]=i;src[4*k+1]=k;src[4*k+2]=j;src[4*k+3]=255-k;
        }
        s35_unpack(src,a,512);s35_fast_unpack(src,b,512);
        assert(!memcmp(a,b,512*3));
        for(int k=0;k<256;k++) {
            src[6*k]=i;src[6*k+1]=j;src[6*k+2]=k;
            src[6*k+3]=j;src[6*k+4]=k;src[6*k+5]=i;
        }
        s35_pack(src,a,512);s35_fast_pack(src,b,512);
        assert(!memcmp(a,b,512*2));
    }
    puts("PASS 16777216 YUV and 16777216 RGB triples in each pair position");
}
