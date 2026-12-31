#!/usr/bin/env python3
"""Check the S17 streaming resampler against a direct 2D reference.

WSL host only. Inputs are generated here. All outputs and the temporary C
executable are discarded on exit. Four patterns include pure colors and
a nonconstant signal covering every filter phase and both image boundaries.
"""
import subprocess,tempfile
from pathlib import Path
code = """#include <stdint.h>
#include <assert.h>
#include <string.h>
""" + (Path(__file__).resolve().parents[1]/"firmware/s17/gallery/filter.inc").read_text() + r"""
static struct pv_lines frame;
static unsigned char row[1296*3];
static uint32_t lcd[360];
static unsigned char value(int pass,int x,int y,int channel){
    if (pass==0) return 255;
    if (pass==1) return 0;
    if (pass==2) return channel==0?255:0;
    return ((x*1477u+y*267u+channel*93u)^(x*17u+y*1234567u))&255;
}
int main(){
    for (int pass=0;pass<=3;pass++){
        int next=0;
        memset(&frame,0x19,sizeof(frame));
        for(int y=0;y<864;y++){
            for(int x=0;x<1296;x++)for(int c=0;c<3;c++)row[x*3+c]=value(pass,x,y,c);
            pv_horizontal(frame.ring[y&7],row);
            while(next<480){
                int start=(next/5)*9+pv_start[next%5];
                int max=start+7;
                if (y<(max>863?863:max)) break;
                pv_vertical(&frame,next);
                pv_pack720(lcd,frame.rgb);
                for(int x=0;x<720;x++){
                    int x0=(x/5)*9+pv_start[x%5];
                    int rgb[3]={0};
                    for(int c=0;c<3;c++){
                        if (pass<3) rgb[c]=value(pass,x,next,c);
                        else {
                            int r=0;
                            for(int j=0;j<8;j++)for(int i=0;i<8;i++) {
                                int xx=x0+i, yy=start+j;
                                if(xx<0)xx=0;if(xx>1295)xx=1295;
                                if(yy<0)yy=0;if(yy>863)yy=863;
                                r+=pv_w[x%5][i]*pv_w[next%5][j]*value(pass,xx,yy,c);
                            }
                            r=(r+2048)>>12; rgb[c]=r<0?0:r>255?255:r;
                        }
                        assert(frame.rgb[x*3+c]==rgb[c]);
                    }
                    assert(((lcd[x/2]>>((x%2)*16+8))&255)==(218*rgb[0]+732*rgb[1]+74*rgb[2]+512)/1024);
                }
                next++;
            }
        }
        assert(next==480);
    }
    return 0;
}"""
with tempfile.TemporaryDirectory() as tmp:
    src=Path(tmp)/'test.c'
    src.write_text(code)
    p=Path(tmp)/'check'
    subprocess.run(['gcc','-O2','-fsanitize=address,undefined','-fno-sanitize-recover=all','-no-pie',str(src),'-o',str(p)],check=True)
    subprocess.run([str(p)],check=True)
print("PASS S17 filter ASAN/UBSAN plus independent 2D reference, all phases, clamp and 720x480 channel packing")
