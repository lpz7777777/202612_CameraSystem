/* SPDX-License-Identifier: GPL-2.0-or-later
 * Transparent dialog only. Outside selection the native ML bars,
 * cropmarks, peaking, histogram and zebras retain their own display. */
extern volatile int studio_lv_shown;

static void film_lv_exposure(void)
{
    /* Canon encodes third stops as 3/8 and 5/8. Match Q's 0.3 / 0.7. */
    const char *tenths="01235789";
    int ev=lens_info.ae, a=ABS(ev);
    char value[80];
    snprintf(value,sizeof(value),"%s    %s    %s    EV %s%d.%d",
        lens_info.raw_shutter?lens_format_shutter(lens_info.raw_shutter):"--",
        lens_info.lens_exists && lens_info.raw_aperture?lens_format_aperture(lens_info.raw_aperture):"F --",
        lens_format_iso(lens_info.raw_iso),ev<0?"-":ev>0?"+":"",a/8,tenths[a&7]-'0');
    bmp_fill(ST_INK,122,86,476,33);
    shelf_center(value,360,101,456,FONT_MED,ST_TEXT,ST_INK);
}

static const char *film_lv_neighbor(int id)
{
    const char *name=studio_film_stock[id].name;
    /* Fit the compact neighbors without truncating speed or film name. */
    if (id==5) return "E100";
    if (id==7) return "Superia 400";
    return id==9 ? name : name + (id>=6 && id<=8 ? 5 : 6);
}

static void film_lv_strip(int id,int enhanced)
{
    char number[12];
    if (id) snprintf(number,sizeof(number),"%02d",id);
    else snprintf(number,sizeof(number),"--");
    bmp_fill(ST_ACCENT,48,42,56,44);
    bmp_fill(ST_INK,104,42,568,44);
    shelf_center(number,76,64,48,FONT_MED_LARGE,COLOR_BLACK,ST_ACCENT);
    st_text(studio_film_stock[id].name,116,47,311,FONT_MED_LARGE,ST_TEXT,ST_INK,0);
    st_text(film_lv_base?"Compare":studio_film_lv_status(),430,47,139,FONT_MED,ST_ACCENT,ST_INK,1);
    bmp_fill(ST_RULE,585,52,1,24);
    shelf_center(enhanced?"LV+":"BASE",629,64,76,FONT_MED,
                 enhanced || film_lv_base?ST_ACCENT:ST_TEXT,ST_INK);
    if (!studio_lv_ui) return;
    film_lv_exposure();
    bmp_fill(ST_INK,48,374,624,74);
    const int n=COUNT(studio_film_stock)-1;
    int prev=id<=1?n:id-1, next=id>=n?1:id+1;
    st_text("<",58,376,18,FONT_MED,ST_ACCENT,ST_INK,0);
    st_text(film_lv_neighbor(prev),82,376,175,FONT_MED,ST_TEXT,ST_INK,0);
    st_text(film_lv_neighbor(next),463,376,175,FONT_MED,ST_TEXT,ST_INK,1);
    st_text(">",642,376,18,FONT_MED,ST_ACCENT,ST_INK,1);
    for (int j=1;j<=n;j++)
    {
        int x=360+(j*2-n-1)*9;
        if (j==id) bmp_fill(ST_ACCENT,x-6,389,13,6);
        else bmp_fill(ST_DIM,x-2,390,5,4);
    }
    bmp_fill(ST_RULE,64,410,592,1);
    shelf_center("Hold left  Base     Right  Hide     SET  Keep     MENU  Undo",
                 360,429,600,FONT_MED,ST_DIM,ST_INK);
}

void studio_film_lv_draw(void)
{
    int id=studio_film_lv_id();
    if (id<0 || id>=COUNT(studio_film_stock)) return;
    BMP_LOCK(
        if (studio_preview_ready() && studio_film_lv_active() &&
            !studio_film_powering_off() && !get_halfshutter_pressed())
        {
            static int hidden;
            int hide=film_lv_hide && film_lv_action==FILM_BROWSE;
            if (studio_preview_clear || (hide && !hidden))
            {
                bmp_fill(COLOR_EMPTY,0,0,720,480);
                studio_preview_clear=0;
                bmp_on();
            }
            hidden=hide;
            if (!hide)
                film_lv_strip(id,id && studio_lv_color && studio_lv_shown==id);
        }
    );
}
