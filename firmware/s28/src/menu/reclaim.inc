/* SPDX-License-Identifier: GPL-2.0-or-later
 * The dashboards are also the controls for a shot in progress. Do not tear
 * them down on every frame. The menu owns a separate, disposable cache of
 * independently verified RLE tiles. No file I/O with menu_sem or BMP_LOCK. */
#define ART_TILES COUNT(shelf_tiles)
#define ART_BIT(i) (1ull<<(i))
extern void *studio_art_take(unsigned bytes);
extern void studio_art_release(void);
#define ART_LEASE_TILES 30
static uint8_t *art_work,*art_tail;
static int art_owned(int i) { return !art_tail || i>=ART_LEASE_TILES; }
static unsigned art_bytes;
static unsigned art_retry_at;
static unsigned art_failures;
static uint64_t art_failed_set;
static volatile unsigned art_reloads,art_errors,art_peak;
static int art_reading;

/* Only the redraw task can populate tiles. The trimmer can only detach
 * while this task is idle and no menu is consuming them. */
void studio_trim_graphics(void)
{
    if (!menu_sem || (menu_shown && !studio_preview) || studio_menu_opening || studio_menu_returning ||
        studio_art_loading || ml_shutdown_requested || (!art_work && !art_bytes) || take_semaphore(menu_sem,1)) return;
    uint8_t *old[ART_TILES]={0},*work=NULL;
    if ((!menu_shown || studio_preview) && !studio_menu_opening && !studio_menu_returning &&
        !studio_art_loading && !studio_popup_active())
    {
        roll_data=NULL; work=art_work; art_work=NULL;
        for (int i=0;i<ART_TILES;i++) if (art_owned(i)) old[i]=shelf_tiles[i];
        if (art_tail) { art_tail=NULL;studio_art_release(); }
        memset(shelf_tiles,0,sizeof(shelf_tiles));
        art_bytes=0;
    }
    give_semaphore(menu_sem);
    if (work) free(work);
    for (int i=0;i<ART_TILES;i++) if (old[i]) free(old[i]);
}

static uint64_t shelf_wanted(struct menu *top)
{
    struct menu_entry *e=get_selected_menu_entry(top);
    if (!e || e->select!=studio_film_select) return 0;
    int id=(int)e->priv,ids[11],pos=-1;
    int total=shelf_items(top,ids,shelf_category);
    for (int i=0;i<total;i++) if (ids[i]==id) pos=i;
    if (pos<0)
    {
        total=shelf_items(top,ids,0);
        for (int i=0;i<total;i++) if (ids[i]==id) pos=i;
    }
    if (pos<0 || id<0 || id>=COUNT(studio_film_stock)) return 0;
    uint64_t want=1;
    if (id) want|=ART_BIT(4+4*id);
    for (int d=-MIN(2,(total-1)/2);d<=MIN(2,total/2);d++)
        want|=ART_BIT(1+4*ids[(total+pos+d)%total]+ABS(d));
    return want;
}

static int art_valid(void)
{
    return menu_shown && !ml_shutdown_requested && !get_halfshutter_pressed() &&
           !studio_popup_active() && studio_rolls && !sensor_cleaning;
}

/* Prefetch sequentially instead of seeking for every change of size when
 * the dial turns. Under severe pressure, retain only the visible set. */
static int shelf_fill(uint64_t want)
{
    uint32_t n=0;
    unsigned need=0;
    for (int i=0;i<ART_TILES;i++)
        if ((want&ART_BIT(i)) && !shelf_tiles[i]) need+=shelf_lengths[i];
    if (!need && art_work) return 1;
    const char *path="ML/data/shelf.dat";
    if (FIO_GetFileSize(path,&n) || n!=SHELF_PACKED || !art_valid()) return 0;
    if (!art_work)
        art_work=__mem_malloc(roll_offsets[1],MEM_LAB_PIN,__FILE__,__LINE__);
    if (!art_work) return 0;
    if (!art_bytes && !art_tail)
    {
        unsigned span=0;
        for (int i=0;i<ART_LEASE_TILES;i++) span+=shelf_lengths[i];
        art_tail=studio_art_take(span);
    }
    const unsigned page=16384u;
    uint8_t *io=__mem_malloc(page,MEM_LAB_PIN|MEM_DMA,__FILE__,__LINE__);
    if (!io) return 0;
    FILE *f=FIO_OpenFile(path,O_RDONLY|O_SYNC);
    int ok=0;
    unsigned pos=0,used=0,ready=0;
    if (f)
    {
        /* Allocate required tiles before attempting speculative fills. */
        uint8_t *held[ART_TILES]={0};
        if (art_tail)
        {
            unsigned at=0;
            for (int i=0;i<ART_LEASE_TILES;i++)
            {
                if (!shelf_tiles[i]) held[i]=art_tail+at;
                at+=shelf_lengths[i];
            }
        }
        for (int i=0;i<ART_TILES;i++)
        {
            if (!(want&ART_BIT(i)) || shelf_tiles[i] || held[i]) continue;
            held[i]=__mem_malloc(shelf_lengths[i],MEM_LAB_PIN,__FILE__,__LINE__);
            if (!held[i])
            {
                for (int k=1;k<ART_TILES;k++)
                    if (art_owned(k) && shelf_tiles[k] && !(want&ART_BIT(k)))
                    {
                        uint8_t *drop=shelf_tiles[k];shelf_tiles[k]=NULL;
                        art_bytes-=shelf_lengths[k];
                        free(drop);
                    }
                held[i]=__mem_malloc(shelf_lengths[i],MEM_LAB_PIN,__FILE__,__LINE__);
                if (!held[i]) goto done;
            }
        }
        int prefetch=1;
        for (int i=0;i<ART_TILES;i++)
        {
            unsigned size=shelf_lengths[i];
            if (prefetch && !held[i] && !shelf_tiles[i])
            {
                held[i]=__mem_malloc(size,MEM_LAB_PIN,__FILE__,__LINE__);
                if (!held[i]) prefetch=0;
            }
            uint8_t *p=held[i];
            for (unsigned j=0;j<size;)
            {
                if (ready==used)
                {
                    int len=MIN(page,SHELF_PACKED-pos);
                    if (!len || !art_valid() || FIO_ReadFile(f,io,len)!=len) goto done;
                    pos+=len;
                    ready=len;used=0;
                }
                unsigned take=MIN(ready-used,size-j);
                if (p) memcpy(p+j,io+used,take);
                used+=take;j+=take;
            }
            if (!p) continue;
            unsigned hash=2166136261u;
            for (unsigned j=0;j<size;j++) hash=(hash^p[j])*16777619u;
            if (hash!=roll_checks[i]) goto done;
            shelf_tiles[i]=p;
            held[i]=NULL;
            art_bytes+=size;
            art_peak=MAX(art_peak,art_bytes);
            ++art_reloads;
        }
        ok=(pos==n && used==ready);
done:
        FIO_CloseFile(f);
        for (int k=0;k<ART_TILES;k++) if (art_owned(k) && held[k]) free(held[k]);
    }
    fio_free(io);
    return ok;
}

static void studio_menu_art(int warm)
{
    if (studio_popup_active() || !menu_shown || ml_shutdown_requested || art_reading) return;
    struct menu *top=get_selected_toplevel_menu();
    if (!top) return;
    if (warm && (roll_data || !studio_style || !studio_rolls || top->icon!=ST_QUICK ||
        edit_mode || !art_valid() || (studio_art_attempted&1))) return;
    int shelf=warm || (studio_style && top->icon==ST_FILM && !edit_mode && studio_rolls);
    struct menu_entry *entry=edit_mode ? get_selected_menu_entry(top) : NULL;
    int theme=entry && entry->priv==&studio_dash_theme;
    if (!shelf && !theme) return;
    if (shelf && roll_data && art_bytes==SHELF_PACKED) return;
    if (take_semaphore(menu_sem,20)) { menu_redraw(); return; }
    uint64_t want=warm?1u:(shelf?shelf_wanted(top):0);
    if (!theme && !want) { give_semaphore(menu_sem); return; }
    unsigned bit=shelf?1u:2u;
    if ((studio_art_attempted&bit) && art_failed_set==want &&
        (art_failures>=3 || (int)(get_ms_clock()-art_retry_at)<0))
    { give_semaphore(menu_sem); return; }
    studio_art_loading=1;
    art_reading=1;
    give_semaphore(menu_sem);
    int ok=1;
    if (shelf) ok=shelf_fill(want);
    else
    {
        extern void studio_load_dials(void);
        studio_load_dials();
    }
    take_semaphore(menu_sem,0);
    if (shelf) roll_data=ok?art_work:NULL;
    if (!ok)
    {
        art_failures=(studio_art_attempted&bit) && art_failed_set==want ? art_failures+1 : 1;
        studio_art_attempted|=bit;
        art_failed_set=want;
        art_retry_at=get_ms_clock()+160;
        ++art_errors;
    }
    else { studio_art_attempted&=~bit; art_failures=0; }
    art_reading=0;
    studio_art_loading=0;
    give_semaphore(menu_sem);
}
