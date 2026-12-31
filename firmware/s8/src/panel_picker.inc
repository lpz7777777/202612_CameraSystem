/* Called by studio_draw_menus under the menu semaphore and BMP_LOCK.
 * Only replace the pickbox's drawing. ML retains settings, key handling
 * and its own front-buffer ownership. */
static int panel_picker(struct menu_entry *entry)
{
    extern int studio_panel_preview(void);
    if (!entry || entry->priv != &studio_dash_theme || !entry->choices ||
        !studio_menu_lcd || lv || EXT_MONITOR_CONNECTED || is_movie_mode() ||
        !studio_panel_preview()) return 0;

    bmp_fill(ST_INK,0,0,720,54);
    for (int i=0; i<4; ++i)
    {
        int active=studio_dash_theme==i;
        int x=15+i*153;
        if (active) bmp_fill(ST_ACCENT,x,7,149,39);
        const char *name=rbf_translate(entry->choices[i]);
        int f=bmp_string_width(FONT_MED_LARGE,name)<=140 ? FONT_MED_LARGE : FONT_MED;
        bmp_printf(FONT(f,active?COLOR_BLACK:ST_TEXT,NO_BG_ERASE) | FONT_ALIGN_CENTER |
                   FONT_TEXT_WIDTH(143), x+74,26-fontspec_height(f)/2,"%s",name);
    }
    bmp_draw_rect(ST_DIM,642,11,62,31);
    bmp_printf(FONT(FONT_MED,ST_TEXT,NO_BG_ERASE)|FONT_ALIGN_CENTER,673,15,"SET");
    draw_line(15,53,704,53,ST_RULE);
    return 1;
}
