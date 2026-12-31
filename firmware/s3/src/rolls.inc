/* SPDX-License-Identifier: GPL-2.0-or-later
 * 240x260 indexed scan lines, offline projection. No camera file I/O on redraw. */
#include "rolls_meta.h"
static uint8_t *roll_data;
void studio_load_rolls(void)
{
    uint32_t size;
    if (roll_data || FIO_GetFileSize("ML/data/rolls.dat",&size) || size != ROLL_SIZE) return;
    int bytes=0;
    uint8_t *p=read_entire_file("ML/data/rolls.dat",&bytes);
    if (!p) return;
    if (bytes==ROLL_SIZE)
    {
        uint8_t *cache=malloc(ROLL_SIZE);
        if (cache)
        {
            memcpy(cache,p,ROLL_SIZE);
            uint32_t sum=2166136261u;
            for (int i=0;i<ROLL_SIZE;i++) sum=(sum^cache[i])*16777619u;
            if (sum==ROLL_HASH) roll_data=cache;
            else free(cache);
        }
    }
    fio_free(p);
}

static int st_roll_blit(unsigned id)
{
    if (!roll_data || !id || id>=COUNT(roll_offsets)) return 0;
    uint8_t *screen=bmp_vram();
    if (!screen) return 0;
    const uint8_t *p=roll_data+roll_offsets[id-1];
    const uint8_t *end=roll_data+roll_offsets[id];
    for (int row=0;row<260;row++)
    {
        uint8_t *dest=screen+(row+100)*BMPPITCH+28;
        for (int x=0;x<240;)
        {
            if (p>=end) return 0;
            int cmd=*p++, n=cmd&127;
            if (!n || x+n>240 || end-p<(cmd>=128?n:1)) return 0;
            if (cmd>=128) { memcpy(dest+x,p,n); p+=n; }
            else memset(dest+x,*p++,n);
            x+=n;
        }
    }
    return p==end;
}

static int st_roll_gallery(struct menu *m,int pos,int total)
{
    static const char *const types[]={
        "Original",
        "Daylight negative","Portrait negative","Vivid negative","Everyday negative","Daylight slide",
        "Soft negative","Color negative","Landscape slide","Tungsten negative","B&W negative"
    };
    struct menu_entry *e=get_selected_menu_entry(m);
    if (!e || e->select!=studio_film_select || !roll_data) return 0;
    unsigned id=(unsigned)e->priv;
    if (id>=COUNT(types)) return 0;
    struct menu_display_info info;
    entry_default_display_info(e,&info);
    info.can_custom_draw=0;
    e->update(e,&info);
    if (id)
    {
        if (!st_roll_blit(id)) return 0;
    }
    else
    {
        for (int i=0;i<4;i++) draw_circle(145,223,69-i,ST_DIM);
        bmp_fill(ST_INK,56,139,90,85);
        for (int i=0;i<4;i++)
        {
            draw_line(102,154+i,146,154+i,ST_DIM);
            draw_line(101,155+i,121,135+i,ST_ACCENT);
            draw_line(101,155+i,121,175+i,ST_ACCENT);
        }
        st_symbol(ICON_ML_SHOOT,133,211,ST_TEXT);
    }

    for (int j=0;j<total && j<11;j++)
        fill_circle(148+18*j-9*(MIN(total,11)-1),381,j==pos-1?5:3,j==pos-1?ST_ACCENT:COLOR_GRAY(30));
    st_text(types[id],301,91,237,FONT_MED,ST_ACCENT,ST_INK,0);
    if (id && info.enabled) st_text("Applied",542,91,151,FONT_MED,ST_ACCENT,ST_INK,1);
    st_text(info.name,300,132,402,FONT_LARGE,ST_TEXT,ST_INK,0);
    bmp_fill(ST_RULE,301,187,391,1);
    st_text("Picture Style",301,201,185,FONT_MED,ST_DIM,ST_INK,0);
    st_text(info.value,488,201,204,FONT_MED_LARGE,ST_TEXT,ST_INK,1);
    st_text("WB shift",301,249,187,FONT_MED,ST_DIM,ST_INK,0);
    st_text(info.rinfo,489,249,203,FONT_MED_LARGE,ST_TEXT,ST_INK,1);
    bmp_fill(ST_RULE,301,301,391,1);
    bmp_fill(ST_ACCENT,301,332,177,43);
    st_text(id?"SET  Apply":"SET  Restore",319,337,153,FONT_MED,COLOR_BLACK,ST_ACCENT,0);
    st_text("Q  List",495,337,196,FONT_MED,ST_TEXT,ST_INK,1);
    st_footer(e,&info,pos,total);
    return 1;
}

/* Only the HUD. Canon renders the preview itself using the confirmed settings. */
void studio_film_lv_draw(void)
{
    int id=studio_film_lv_id();
    if (id<1 || id>=COUNT(studio_film_stock)) return;
    BMP_LOCK(
        if (lv && DISPLAY_IS_ON && !gui_menu_shown() && studio_film_lv_active() &&
            !studio_film_powering_off() && liveview_display_idle())
        {
            char number[12];
            snprintf(number,sizeof(number),"%02d",id);
            bmp_fill(ST_INK,58,51,604,44);
            bmp_fill(ST_ACCENT,58,51,54,44);
            st_text(number,70,57,41,FONT_MED,COLOR_BLACK,ST_ACCENT,0);
            st_text(studio_film_stock[id].name,123,57,351,FONT_MED_LARGE,ST_TEXT,ST_INK,0);
            st_text(studio_film_lv_status(),476,57,171,FONT_MED,ST_ACCENT,ST_INK,1);
            const char *tips="Dial: film    SET: keep    MENU: undo";
            int w=MIN(544,bmp_string_width(FONT_MED,rbf_translate(tips)));
            bmp_fill(ST_INK,340-w/2,384,w+40,37);
            st_text(tips,360-w/2,386,w,FONT_MED,ST_TEXT,ST_INK,0);
        }
    );
}
