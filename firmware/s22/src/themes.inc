#define ART_C 23544u
#define ART_E 236453u
#define ART_FACE 269723u
/* SPDX-License-Identifier: GPL-2.0-or-later
 * The validated dials.dat on disk retains the S9 format. Keep the two
 * faces common, and three detachable theme-specific payloads. Each load
 * computes the full checksum before publishing any new pointers. */
static uint8_t *panel_art[4];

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
    uint8_t *next[4]={0};
    static const unsigned sizes[]={
        IRIS_POLAR-ART_FACE,ART_C + PANEL_SIZE-IRIS_POLAR,ART_E-ART_C,ART_FACE-ART_E
    };
    static const unsigned end[]={ART_C,ART_E,ART_FACE,IRIS_POLAR,PANEL_SIZE};
    static const unsigned char theme[]={1,2,3,0,1};
    unsigned pos=0;
    uint32_t hash=2166136261u;
    if (f)
    {
        for (unsigned i=0; i<4; i++)
            if (!(i?panel_art[i]:panel_data))
                next[i]=__mem_malloc(sizes[i],flags,__FILE__,__LINE__);
        for (unsigned i=0; i<5; i++)
        {
            uint8_t *dest=next[theme[i]];
            if (i==4 && dest) dest+=ART_C;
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
            for (unsigned i=1;i<4;i++) if (next[i]) panel_art[i]=next[i];
            if (next[0]) panel_data=next[0];
            goto close;
        }
fail:
        for (unsigned i=0;i<4;i++) if (next[i]) free(next[i]);
close:
        FIO_CloseFile(f);
    }
    fio_free(io);
}

/* menu_sem prevents a concurrent picker. BMP_LOCK serializes the
 * dashboard and Q painter. The caller frees detached blocks outside
 * both locks. No canvas, font or active artwork can be reclaimed. */
void studio_detach_themes(uint8_t **out)
{
    BMP_LOCK(
        int keep=studio_dash_theme;
        for (int i=1;i<4;i++)
            if (i!=keep)
            {
                out[i]=panel_art[i];
                panel_art[i]=NULL;
            }
    )
}
