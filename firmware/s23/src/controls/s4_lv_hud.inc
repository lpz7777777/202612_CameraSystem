/* HUD labels reflect the last frame actually handed to the LCD. */
extern volatile int studio_lv_shown;
void studio_film_lv_draw(void)
{
    int id=studio_film_lv_id();
    if (id<0 || id>=COUNT(studio_film_stock)) return;
    BMP_LOCK(
        if (studio_preview_ready() && studio_film_lv_active() && !studio_film_powering_off())
        {
            if (studio_preview_clear)
            {
                bmp_fill(COLOR_EMPTY,0,0,720,480);
                studio_preview_clear=0;
                bmp_on();
            }
            char number[12];
            if (id) snprintf(number,sizeof(number),"%02d",id);
            else snprintf(number,sizeof(number),"--");
            bmp_fill(ST_INK,58,51,604,44);
            bmp_fill(ST_ACCENT,58,51,54,44);
            st_text(number,70,57,41,FONT_MED,COLOR_BLACK,ST_ACCENT,0);
            st_text(id?studio_film_stock[id].name:"Original",123,57,351,FONT_MED_LARGE,ST_TEXT,ST_INK,0);
            st_text(studio_film_lv_status(),476,57,171,FONT_MED,ST_ACCENT,ST_INK,1);
            if (id)
            {
                int showing=studio_lv_color && id==studio_lv_shown;
                bmp_fill(ST_INK,588,95,74,30);
                st_text(showing?"LV+":"BASE",596,92,58,FONT_MED,showing?ST_ACCENT:ST_TEXT,ST_INK,1);
            }
            else bmp_fill(COLOR_EMPTY,588,95,74,30);
            const char *tips="Dial or Up/Down    SET keep    MENU undo";
            int w=MIN(544,bmp_string_width(FONT_MED,rbf_translate(tips)));
            bmp_fill(ST_INK,340-w/2,384,w+40,37);
            st_text(tips,360-w/2,386,w,FONT_MED,ST_TEXT,ST_INK,0);
        }
    );
}
