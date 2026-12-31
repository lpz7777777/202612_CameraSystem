#define ART_C 23544u
#define ART_E 236453u
#define ART_FACE 269723u
/* SPDX-License-Identifier: GPL-2.0-or-later
 * The validated dials.dat on disk retains the S9 format. Keep the two
 * faces and three theme payloads resident across development.
 * The iris bezel and tables each fit under the measured 241540-byte gap. Each load
 * computes the full checksum before publishing any new pointers. */
static uint8_t *panel_art[4], *iris_tables;

void studio_load_dials(void)
{
    uint32_t n;
    const char *path="ML/data/dials.dat";
    if (panel_data && panel_art[1] && panel_art[2] && panel_art[3]) return;
    if (FIO_GetFileSize(path,&n) || n!=PANEL_SIZE) return;
    /* Independent non-photo allocations on reload. Small arena reserves
     * used here match the lab's pinned stream reserve. */
    int flags=panel_data ? MEM_LAB_PIN : 0;
    uint8_t *io=__mem_malloc(32768,flags|MEM_DMA,__FILE__,__LINE__);
    if (!io) return;
    FILE *f=FIO_OpenFile(path,O_RDONLY|O_SYNC);
    uint8_t *next[5]={0};
    static const unsigned sizes[]={
        IRIS_POLAR-ART_FACE,ART_C,ART_E-ART_C,ART_FACE-ART_E,PANEL_SIZE-IRIS_POLAR
    };
    static const unsigned end[]={ART_C,ART_E,ART_FACE,IRIS_POLAR,PANEL_SIZE};
    static const unsigned char theme[]={1,2,3,0,4};
    unsigned pos=0;
    uint32_t hash=2166136261u;
    if (f)
    {
        for (unsigned i=0; i<4; i++)
            if (!(i?panel_art[i]:panel_data))
                next[i]=__mem_malloc(sizes[i],flags,__FILE__,__LINE__);
        if (next[1])
        {
            next[4]=__mem_malloc(sizes[4],flags,__FILE__,__LINE__);
            if (!next[4]) {free(next[1]); next[1]=0;}
        }
        for (unsigned i=0; i<5; i++)
        {
            uint8_t *dest=next[theme[i]];
            while (pos<end[i])
            {
                int len=MIN(end[i]-pos,32768u);
                if (FIO_ReadFile(f,io,len)!=len) goto fail;
                /* Read DMA memory once, hash from cached memory when possible. */
                if (dest) memcpy(dest,io,len);
                const uint8_t *p=dest ? dest : io;
                for (int j=0;j<len;j++) hash=(hash^p[j])*16777619u;
                pos+=len;
                if (dest) dest+=len;
            }
        }
        if (hash==PANEL_FNV && (panel_data || next[0]))
        {
            /* The public bezel pointer is the final readiness flag. */
            if (next[4]) iris_tables=next[4];
            __asm__ volatile("" ::: "memory");
            for (unsigned i=1;i<4;i++) if (next[i]) panel_art[i]=next[i];
            if (next[0]) panel_data=next[0];
            goto close;
        }
fail:
        for (unsigned i=0;i<5;i++) if (next[i]) free(next[i]);
close:
        FIO_CloseFile(f);
    }
    fio_free(io);
}

