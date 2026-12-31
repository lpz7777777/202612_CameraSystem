/* SPDX-License-Identifier: GPL-2.0-or-later
 * Host-only control images for --generate. Profiles are illustrative, not predictions.
 */
#define main analysis_main
#include "band.c"
#undef main

int main(int argc,char **argv){
    assert(argc==3);
    load_uyvy(argv[1]);
    int mode=atoi(argv[2]);
    assert(mode>=0 && mode<=2);
    for(int k=0;k<2;k++)for(int j=0;j<64;j++)unity[k][j]=mode;
    Blob b=encode(mode ? unity:NULL);
    assert(fwrite(b.data,1,b.len,stdout)==b.len);
    free(b.data);
    return 0;
}
