/* GPL-2.0-or-later. Offline candidate. Initialize once before any jobs.
 * No dynamic allocation or implicit state transitions in the pixel loop.
 * Q16 signed offsets are identical to IJG v10. */
struct uv { int green; int offset; };
struct coeff { int y,u,v; };
static struct uv blue[256],red[256];
static unsigned char clip[768];
#ifdef S35_BENCH
static struct coeff kr[256],kg[256],kb[256];
#endif
void s35_setup(void)
{
    for(int i=0;i<256;i++) {
        int delta=(i^128)-128;
        blue[i]=(struct uv){32768-22553*delta,256+((116130*delta+32768)>>16)};
        red[i]=(struct uv){-46802*delta,256+((91881*delta+32768)>>16)};
        clip[i]=0;clip[256+i]=(unsigned char)i;clip[512+i]=255;
#ifdef S35_BENCH
        kr[i]=(struct coeff){19595*i+32768,8421375-11058*i,32768*i};
        kg[i]=(struct coeff){38470*i,-21710*i,8421375-27439*i};
        kb[i]=(struct coeff){7471*i,32768*i,-5329*i};
#endif
    }
}
void s35_fast_unpack(const unsigned char *p,unsigned char *q,unsigned width)
{
    if (!p || !q || width<2 || (width&1) || width>5184) return;
    do {
        struct uv b=blue[p[0]],r=red[p[2]];
        unsigned g=256+((b.green+r.green)>>16);
        unsigned x=p[1],y=p[3];
        q[0]=clip[r.offset+x];q[1]=clip[g+x];q[2]=clip[b.offset+x];
        q[3]=clip[r.offset+y];q[4]=clip[g+y];q[5]=clip[b.offset+y];
        p+=4;q+=6;
    } while ((width-=2)!=0);
}
#ifdef S35_BENCH
void s35_fast_pack(const unsigned char *p,unsigned char *q,unsigned width)
{
    if (!p || !q || width<2 || (width&1) || width>5184) return;
    unsigned bias=0;
    do {
        struct coeff a=kr[p[0]],b=kg[p[1]],c=kb[p[2]];
        int u=(a.u+b.u+c.u)>>16,v=(a.v+b.v+c.v)>>16;
        q[1]=(unsigned char)((a.y+b.y+c.y)>>16);
        a=kr[p[3]];b=kg[p[4]];c=kb[p[5]];
        q[3]=(unsigned char)((a.y+b.y+c.y)>>16);
        q[0]=(unsigned char)(((u+((a.u+b.u+c.u)>>16)+bias)>>1)^128);
        q[2]=(unsigned char)(((v+((a.v+b.v+c.v)>>16)+bias)>>1)^128);
        bias^=1;p+=6;q+=4;
    } while ((width-=2)!=0);
}
#endif
