/* SPDX-License-Identifier: GPL-2.0-or-later
 * Studio S4. A pre-lit film shelf and a six-row index, drawn in the ML idle
 * bitmap. All assets are native palette runs. No disk I/O while browsing. */
#include "shelf_meta.h"
#include "sweep.h"

void studio_load_rolls(void)
{
    const char *path="ML/data/shelf.dat";
    uint32_t size;
    if (roll_data || FIO_GetFileSize(path,&size) || size!=ROLL_SIZE) return;
    /* One cached copy and a short, aligned I/O buffer, even on cold boot. */
    unsigned flags=studio_art_loading ? MEM_LAB_PIN : 0;
    uint8_t *cache=__mem_malloc(ROLL_SIZE,flags,__FILE__,__LINE__);
    if (!cache) return;
    uint8_t *io=__mem_malloc(32768,flags|MEM_DMA,__FILE__,__LINE__);
    if (!io) {free(cache);return;}
    FILE *f=FIO_OpenFile(path,O_RDONLY|O_SYNC);
    unsigned n=0;
    if (f)
    {
        while (n<ROLL_SIZE)
        {
            int chunk=MIN(32768,ROLL_SIZE-n);
            if (FIO_ReadFile(f,io,chunk)!=chunk) break;
            memcpy(cache+n,io,chunk);
            n+=chunk;
        }
        FIO_CloseFile(f);
    }
    fio_free(io);
    uint32_t sum=2166136261u;
    for (unsigned i=0;i<n;i++) sum=(sum^cache[i])*16777619u;
    if (n==ROLL_SIZE && sum==ROLL_HASH) roll_data=cache;
    else free(cache);
}

/* A zero pixel lets the light on the backdrop show through the film holes. */
static int shelf_blit(int index, int x, int y, int width, int height)
{
    if (!roll_data || index<0 || index>=COUNT(roll_offsets)-1 ||
        x<0 || y<0 || x+width>720 || y+height>480) return 0;
    uint8_t *screen=bmp_vram();
    if (!screen) return 0;
    /* Image 0 stores the entire sweep as 180 samples per line. Each sample
     * expands to four consecutive native indices with one aligned store. */
    if (!index)
    {
        if (x!=0 || width!=720 || ((uintptr_t)screen&3)) return 0;
        width/=4;
    }
    const uint8_t *p=roll_data+roll_offsets[index];
    const uint8_t *end=roll_data+roll_offsets[index+1];
    for (int row=0;row<height;row++)
    {
        uint8_t *dest=screen+(row+y)*BMPPITCH+x;
        for (int col=0;col<width;)
        {
            if (p>=end) return 0;
            int cmd=*p++, n=cmd&127;
            if (!n || col+n>width || end-p<(cmd>=128?n:1)) return 0;
            if (!index)
            {
                const uint32_t *levels=shelf_levels[row&3];
                uint32_t *words=(uint32_t*)dest+col;
                for (int i=0;i<n;i++)
                {
                    unsigned sample=p[cmd>=128?i:0];
                    words[i]=(39u+(sample>>4))*0x01010101u+levels[sample&15];
                }
                p+=cmd>=128?n:1;
            }
            else if (cmd>=128)
            {
                for (int i=0;i<n;i++) if (p[i]) dest[col+i]=p[i]==COLOR_DARK_ORANGE_MOD ? 4 : p[i];
                p+=n;
            }
            else
            {
                if (*p) memset(dest+col,*p==COLOR_DARK_ORANGE_MOD ? 4 : *p,n);
                p++;
            }
            col+=n;
        }
    }
    return p==end;
}

/* Center localized variable-width labels without erasing the surrounding art. */
static void shelf_center(const char *key,int cx,int cy,int maxw,int font,int ink,int bg)
{
    if (!key || !*key) return;
    int w=bmp_string_width(font,rbf_translate(key));
    if (w>maxw)
    {
        font=FONT_MED;
        w=bmp_string_width(font,rbf_translate(key));
    }
    st_text(key,cx-MIN(maxw,w)/2,cy-16,maxw,font,ink,bg,0);
}

static void shelf_pill(int cx,int cy,int w,int h,int c)
{
    int x=cx-w/2, y=cy-h/2;
    bmp_fill(c,x+8,y,w-16,1);
    bmp_fill(c,x+8,y+h-1,w-16,1);
    for (int j=0;j<2;j++) for(int k=0;k<2;k++)
    {
        int a=j?x+w-1:x, b=k?y+h-1:y, sx=j?-1:1, sy=k?-1:1;
        draw_line(a+8*sx,b,a+4*sx,b+sy,c);
        draw_line(a+4*sx,b+sy,a+sx,b+4*sy,c);
        draw_line(a+sx,b+4*sy,a,b+8*sy,c);
    }
    bmp_fill(c,x,y+8,1,h-16);
    bmp_fill(c,x+w-1,y+8,1,h-16);
}

/* The first 55 px always belong to the standard Studio tab bar. */
static void shelf_categories(int category, int active, int stock)
{
    int raw=(pic_quality&0x60000) && !(pic_quality&0x10000);
    if (active || (raw && stock))
        st_text(active?(raw?"Applied / RAW":"Applied"):"RAW preview",
                491,59,206,FONT_MED,active?ST_ACCENT:ST_DIM,ST_INK,1);
    static const char *const names[]={"All","Color film","Slide","B&W","Cinema"};
    for (int j=0;j<5;j++)
    {
        int cx=65+86*j;
        const char *name=(j==1 && !(ml_language && rbf_language_available()))?"Color":names[j];
        shelf_center(name,cx,75,82,FONT_MED,j==category?ST_ACCENT:ST_DIM,ST_INK);
        if (j==category) bmp_fill(ST_ACCENT,cx-14,88,28,3);
    }
}

static void shelf_key(int x,int w,const char *key,const char *hint,int hintw,int fg,int arrows)
{
    int y=459;
    bmp_draw_rect(COLOR_GRAY(49),x,y-13,w,26);
    if (arrows)
    {
        for(int i=0;i<7;i++) for (int k=-1;k<=1;k+=2)
        {
            if (arrows==1) bmp_fill(fg,x+w/2+k*(11-i),y-i,1,1+2*i);
            else bmp_fill(fg,x+w/2+k*8-i,y+k*(5-i),1+2*i,1);
        }
    }
    else shelf_center(key,x+w/2,y,w-4,FONT_MED,fg,ST_INK);
    if (hint) st_text(hint,x+w+9,y-16,hintw,FONT_MED,fg,ST_INK,0);
}

static void shelf_footer(int restore)
{
    bmp_fill(ST_RULE,18,439,684,1);
    if (audio_meters_are_drawn()) return;
    if (lv && !is_movie_mode() && !RECORDING && !restore)
    {
        shelf_key(19,60,"Dial","Roll",62,ST_TEXT,0);
        shelf_key(162,42,0,"Shelf",62,ST_TEXT,2);
        shelf_key(287,66,"PLAY","Preview",91,ST_ACCENT,0);
        shelf_key(469,51,"SET","Load",63,ST_TEXT,0);
        shelf_key(603,32,"Q","List",66,ST_TEXT,0);
        return;
    }
    shelf_key(20,42,0,"Tabs",65,ST_TEXT,1);
    shelf_key(150,62,"Dial","Roll",68,ST_TEXT,0);
    shelf_key(301,42,0,"Shelf",70,ST_TEXT,2);
    shelf_key(436,58,"SET",restore?"Recall":"Load",85,ST_ACCENT,0);
    shelf_key(600,33,"Q","List",65,ST_TEXT,0);
}

static int shelf_render(struct menu *m)
{
    struct menu_entry *e=get_selected_menu_entry(m);
    if (!e || e->select!=studio_film_select || !roll_data) return 0;
    int id=(int)e->priv;
    int ids[11], pos=-1;
    int total=shelf_items(m,ids,shelf_category);
    for (int i=0;i<total;i++) if (ids[i]==id) pos=i;
    if (pos<0)
    {
        shelf_category=0;
        total=shelf_items(m,ids,0);
        for (int i=0;i<total;i++) if (ids[i]==id) pos=i;
    }
    if (pos<0 || id<0 || id>=COUNT(studio_film_stock)) return 0;
    struct menu_display_info info;
    entry_default_display_info(e,&info);
    info.can_custom_draw=0;
    e->update(e,&info);
    if (!shelf_blit(0,0,89,720,220)) return 0;
    shelf_categories(shelf_category,id && info.enabled,id);
    /* Do not duplicate a roll to fill an empty slot in a small category. */
    static const int x[]={13,132,296,474,620};
    static const int y[]={98,142,165}, widths[]={180,130,96}, heights[]={212,153,113};
    for (int d=-2;d<=2;d++)
    {
        if (d < -MIN(2,(total-1)/2) || d > MIN(2,total/2)) continue;
        int slot=ABS(d), stock=ids[(total+pos+d)%total];
        if (!shelf_blit(1+4*stock+slot,x[d+2],y[slot],widths[slot],heights[slot])) return 0;
    }
    for (int j=0;j<total;j++)
    {
        int px=360+19*j-19*(total-1)/2;
        if (j==pos) {
            bmp_fill(ST_ACCENT,px-7,305,15,5);
            bmp_fill(ST_ACCENT,px-8,306,17,3);
        }
        else fill_circle(px,307,2,COLOR_GRAY(50));
    }
    if (id)
    {
        if (!shelf_blit(4+4*id,136,315,448,60)) return 0;
        static const char *const tags[] = {"INFO  --","INFO  U1","INFO  U2","INFO  U3"};
        int slot = studio_slot(id);
        shelf_center("+ Develop",68,324,130,FONT_MED,ST_TEXT,ST_INK);
        shelf_center(lab_busy()?"- Cancel":studio_lab_auto?"- Auto ON":"- Auto OFF",
                     68,353,131,FONT_MED,ST_ACCENT,ST_INK);
        shelf_center(tags[slot],644,338,132,FONT_MED,slot?ST_ACCENT:ST_DIM,ST_INK);
    }
    else
    {
        shelf_center("EOS  700D",360,327,290,FONT_MED,ST_ACCENT,ST_INK);
        shelf_center("Restore original",360,357,420,FONT_LARGE,ST_TEXT,ST_INK);
    }

    const char *note=e->help;
    int warn=info.warning[0] && !streq(info.warning,"RAW only. Style affects the preview. SET to apply.")
        && !streq(info.warning,"Applied. JPEG look, RAW data unchanged.")
        && !streq(info.warning,"Applied. RAW only, preview changes.");
    char progress[96];
    const char *labmsg=lab_note(progress,sizeof(progress));
    if (warn) note=info.warning;
    if (labmsg && id) { note=labmsg; warn=1; }
    shelf_center(note,360,386,688,FONT_MED,warn?ST_ACCENT:ST_DIM,ST_INK);
    static const char *const speeds[]={"EOS","ISO 200","ISO 400","ISO 100","ISO 400","ISO 100","ISO 200","ISO 400","ISO 50","ISO 800","ISO 400"};
    char wb[40];
    if (info.rinfo[0]) snprintf(wb,sizeof(wb),"WB  %s",info.rinfo);
    else snprintf(wb,sizeof(wb),"WB  --");
    int stylew=COERCE(bmp_string_width(FONT_MED,rbf_translate(info.value))+38,107,208);
    int s=360-(stylew+275)/2;
    shelf_pill(s+56,418,112,32,COLOR_GRAY(45));
    shelf_center(speeds[id],s+56,418,100,FONT_MED,ST_TEXT,ST_INK);
    shelf_pill(s+124+stylew/2,418,stylew,32,COLOR_GRAY(45));
    shelf_center(info.value,s+124+stylew/2,418,stylew-14,FONT_MED,ST_TEXT,ST_INK);
    shelf_pill(s+205+stylew,418,138,32,ST_ACCENT);
    shelf_center(wb,s+205+stylew,418,128,FONT_MED,ST_ACCENT,ST_INK);
    shelf_footer(!id);
    return 1;
}

/* Each strip starts flush left. The other three edges lean 15 px across
 * the 48 px height. No selection tint enters the stock's color area. */
static void shelf_stripe(int id,int y)
{
    static const uint8_t swatch[][3]={
        {74,57,47},{91,19,15},{16,15,95},{93,8,15},{119,115,15},
        {122,113,104},{1,6,91},{22,7,14},{1,88,22},{50,81,91},{73,52,41}
    };
    if (id<0 || id>=COUNT(swatch)) return;
    uint8_t *v=bmp_vram();
    if (!v) return;
    for (int j=0;j<48;j++)
    {
        int w=60+j*15/47;
        uint8_t *p=v+(y+j)*BMPPITCH+15;
        memset(p,swatch[id][0],w);
        memset(p+w,swatch[id][1],43);
        memset(p+w+43,swatch[id][2],50);
    }
}

static void shelf_index(struct menu *m,int pos,int total)
{
    const int rows=6, offset=m->scroll_pos;
    int n=0, row=0;
    for (struct menu_entry *e=m->children;e && row<rows;e=e->next)
    {
        if (!is_visible(e)) continue;
        if (n++<offset) continue;
        int y=60+row*58, sel=e->selected;
        struct menu_display_info info;
        entry_default_display_info(e,&info);
        info.can_custom_draw=0;
        if (e->update) e->update(e,&info);
        int id=(int)e->priv;
        int bg=sel?COLOR_GRAY(13):COLOR_BLACK;
        bmp_fill(bg,0,y,708,57);
        if (sel) bmp_fill(ST_ACCENT,4,y+5,6,48);
        bmp_fill(COLOR_GRAY(24),14,y+57,684,1);
        shelf_stripe(id,y+5);
        if (id && info.enabled) fill_circle(194,y+29,4,ST_ACCENT);
        const char *name=info.name;
        int localized=ml_language && rbf_language_available();
        st_text(name,205,y+13,localized?291:260,FONT_MED_LARGE,sel?ST_ACCENT:ST_TEXT,bg,0);
        st_text(info.value,localized?505:473,y+13,localized?109:141,FONT_MED_LARGE,ST_TEXT,bg,0);
        st_text(info.rinfo,614,y+13,84,FONT_MED_LARGE,ST_TEXT,bg,1);
        if (sel)
        {
            if (!roll_data && !info.warning[0])
                snprintf(info.help,MENU_MAX_HELP_LEN,"Artwork unavailable. List only.");
            char progress[96];
            const char *msg=lab_note(progress,sizeof(progress));
            if (id && (msg || !info.warning[0]))
                snprintf(info.warning,MENU_MAX_WARNING_LEN,"%s",msg?msg:
                    studio_lab_auto?"Auto on. + Develop, - Auto off":"Auto off. + Develop, - Auto on");
            st_footer(e,&info,pos,total);
        }
        row++;
    }
    if (total>rows)
    {
        int height=348, thumb=height*rows/total;
        bmp_fill(ST_RULE,712,60,3,height);
        bmp_fill(ST_ACCENT,712,60+(height-thumb)*offset/(total-rows),3,thumb);
    }
}
