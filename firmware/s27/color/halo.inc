    int s=f->step;
    if (s==8 && !(f->w&7)) {
        /* Four clamped pixels at each end; eight exact odd phases in between.
         * Pack two copies in a word if the two samples coincide. */
        typedef uint32_t __attribute__((may_alias)) pair_t;
        pair_t *row=(pair_t *)out;
        unsigned a=f->tmp[0];
        row[0]=row[1]=a|(a<<16);
        for (int i=1;i<f->gw;++i) {
            unsigned b=f->tmp[i];
            if (a==b) {
                unsigned p=a|(a<<16);
                row[2]=p; row[3]=p; row[4]=p; row[5]=p;
            } else {
                int v=15*(int)a+(int)b+8, step=2*((int)b-(int)a);
                for (int j=0;j<4;j++) {
                    unsigned left=v>>4;
                    v+=step;
                    row[2+j]=left|((unsigned)(v>>4)<<16);
                    v+=step;
                }
            }
            row+=4;
            a=b;
        }
        row[2]=row[3]=a|(a<<16);
    } else for (int x=0;x<f->w;++x)
    {
        int u=x+s/2;
        int i=u>>f->bits;
        int t=s==1?2:2*(u&(s-1))+1;
        int value=(2*s-t)*f->tmp[SF_MAX(0,i-1)]+t*f->tmp[SF_MIN(f->gw-1,i)];
        out[x]=(uint16_t)((value+s)>>(1+f->bits));
    }
    /* Four 32-pixel subtiles pack into each existing mask byte. A tile is
     * dark if both its adjacent bands, including the interpolation border,
     * are strictly below the first nonzero Q12 rounding step. */
    uint8_t *active=(uint8_t *)(f->tmp+f->gw)+(y&1)*SF_TILES;
    int cells=32>>f->bits;
    for (int k=0,x=0;x<f->gw;++k,x+=cells)
    {
        unsigned peak=0;
        int end=SF_MIN(x+cells,f->gw-1);
        for (int j=SF_MAX(0,x-1);j<=end;++j)
            if (f->tmp[j]>peak) peak=f->tmp[j];
        if (!(k&3)) active[k>>2]=0;
        if (peak*f->halo_gain>=2048) active[k>>2]|=1u<<(k&3);
    }
