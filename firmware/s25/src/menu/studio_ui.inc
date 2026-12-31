/* Studio for 700D. GPL-2.0. Called inside ML's menu semaphore and double buffer. */
#define ST_INK COLOR_GRAY(3)
#define ST_DIM COLOR_GRAY(65)
#define ST_RULE COLOR_GRAY(15)
#define ST_ACCENT COLOR_YELLOW
#define ST_TEXT COLOR_WHITE
#define ST_ROW_H 43
#define ST_TOP 63

/* 24 px optical grid shared by the top navigation and the Quick page. */
static void st_symbol(int id, int x, int y, int ink)
{
#define ST_L(a,b,c,d) do {draw_line(x+(a),y+(b),x+(c),y+(d),ink); \
                          draw_line(x+(a)+((a)==(c)),y+(b)+((a)!=(c)),x+(c)+((a)==(c)),y+(d)+((a)!=(c)),ink);}while(0)
#define ST_BOX(a,b,w,h) do {bmp_draw_rect(ink,x+(a),y+(b),w,h);bmp_draw_rect(ink,x+(a)+1,y+(b)+1,(w)-2,(h)-2);}while(0)
#define ST_DOT(a,b,r) fill_circle(x+(a),y+(b),r,ink)
#define ST_O(a,b,r) do {draw_circle(x+(a),y+(b),r,ink);draw_circle(x+(a),y+(b),(r)-1,ink);}while(0)
    switch (id)
    {
        case ST_QUICK:
            ST_L(14,1,4,14); ST_L(4,14,11,14); ST_L(11,14,9,22);
            ST_L(9,22,20,9); ST_L(20,9,13,9); ST_L(13,9,14,1);
            break;
        case ST_FILM:
            ST_BOX(1,3,22,18); ST_L(6,4,6,20); ST_L(17,4,17,20);
            ST_L(2,9,6,9); ST_L(2,14,6,14); ST_L(18,9,22,9); ST_L(18,14,22,14);
            break;
        case ST_TOOLS:
            ST_BOX(3,1,18,22); ST_L(6,6,18,6);
            for (int i=0;i<3;i++) for (int j=0;j<2;j++) ST_DOT(7+5*i,12+j*5,1);
            break;
        case ICON_ML_EXPO:
            ST_BOX(2,2,20,20); ST_L(3,20,20,3); ST_L(5,8,11,8);
            ST_L(8,5,8,11); ST_L(13,16,19,16);
            break;
        case ICON_ML_OVERLAY:
            ST_L(1,18,7,6); ST_L(7,6,11,14); ST_L(11,14,16,3);
            ST_L(16,3,23,18); ST_L(1,19,23,19); break;
        case ICON_ML_MOVIE:
            ST_BOX(1,5,15,14); ST_L(16,10,22,6); ST_L(22,6,22,18); ST_L(16,14,22,18); break;
        case ICON_ML_SHOOT:
            ST_BOX(1,6,22,15); ST_L(7,6,9,3); ST_L(9,3,15,3); ST_L(15,3,17,6);
            ST_O(12,13,5); break;
        case ICON_ML_FOCUS:
            for(int i=-1;i<=1;i+=2) for(int j=-1;j<=1;j+=2) {
                ST_L(12+i*10,12+j*10,12+i*4,12+j*10);
                ST_L(12+i*10,12+j*10,12+i*10,12+j*4);
            }
            ST_DOT(12,12,3); break;
        case ICON_ML_DISPLAY:
            ST_BOX(1,3,22,15); ST_L(12,18,12,21); ST_L(7,21,17,21); break;
        case ICON_ML_PREFS:
            for(int j=0;j<3;j++) {
                ST_L(2,4+7*j,22,4+7*j); ST_DOT(j==1?16:8,4+7*j,3);
            } break;
        case ICON_ML_MODULES:
            ST_BOX(2,2,8,8); ST_BOX(14,2,8,8); ST_BOX(2,14,8,8); ST_BOX(14,14,8,8); break;
        case ICON_ML_MYMENU:
            ST_L(12,1,15,9); ST_L(15,9,23,9); ST_L(23,9,17,14); ST_L(17,14,19,22);
            ST_L(19,22,12,17); ST_L(12,17,5,22); ST_L(5,22,7,14); ST_L(7,14,1,9);
            ST_L(1,9,9,9); ST_L(9,9,12,1); break;
        case ICON_ML_MODIFIED:
            ST_L(12,2,1,21); ST_L(1,21,23,21); ST_L(23,21,12,2); break;
        case ICON_ML_INFO:
            ST_O(12,12,10); ST_DOT(12,7,1); ST_L(12,11,12,17); break;
        case ICON_ML_DEBUG:
            ST_L(7,6,1,12); ST_L(1,12,7,18); ST_L(17,6,23,12); ST_L(23,12,17,18);
            ST_L(14,4,10,20); break;
        case 1:
            ST_O(12,13,9); ST_L(9,1,15,1); ST_L(12,7,12,13); ST_L(12,13,16,15); break;
        case 2:
            ST_L(1,4,5,4); ST_L(1,4,1,20); ST_L(1,20,5,20); ST_L(18,4,22,4);
            ST_L(22,4,22,20); ST_L(18,20,22,20); ST_L(7,12,16,12); ST_L(12,8,12,16); break;
        case 3:
            ST_L(1,8,12,2); ST_L(12,2,23,8); ST_L(23,8,12,14); ST_L(12,14,1,8);
            ST_L(1,12,12,18); ST_L(12,18,23,12); ST_L(1,16,12,22); ST_L(12,22,23,16); break;
        case 4:
            ST_BOX(2,3,20,18); ST_L(2,12,11,3); ST_L(3,20,20,3); ST_L(12,20,22,10); break;
        case 5: /* dashboard gauge */
            ST_O(12,12,11); ST_DOT(12,13,2); ST_L(12,13,18,7);
            ST_L(12,4,12,6); ST_L(5,12,7,12); ST_L(7,7,8,8); break;
        default:
            if (id<0 && id>=-18) bfnt_draw_char(id,x-5,y-11,ink,NO_BG_ERASE);
            else ST_O(12,12,6);
    }
#undef ST_L
#undef ST_BOX
#undef ST_O
#undef ST_DOT
}

/* Measure the localized string before clipping. Never use a label as a format. */
static void st_text(const char *source, int x, int y, int w, int font, int fg, int bg, int right)
{
    if (!source || !source[0] || w <= 0) return;
    const char *s=rbf_translate(source);
    int width=bmp_string_width(font,s);
    if (width>w && font!=FONT_MED) {font=FONT_MED;width=bmp_string_width(font,s);}
    char clipped[128];
    if (width>w)
    {
        int n=bmp_strlen_clipped(font,s,w-14);
        n=MAX(0,MIN(n,123));
        while(n && ((unsigned char)s[n] & 0xc0)==0x80) n--;
        memcpy(clipped,s,n);
        memcpy(clipped+n,"...",4);
        s=clipped;
        width=bmp_string_width(font,s);
    }
    if (right) x+=MAX(0,w-width);
    if (font==FONT_MED) y+=4;
    else if (font==FONT_MED_LARGE) y+=2;
    bmp_printf(FONT(font,fg,bg),x,y,"%s",s);
}

static void st_header(struct menu *active, int sub)
{
    if (sub)
    {
        st_symbol(ICON_ML_FOCUS,18,17,ST_ACCENT);
        st_text(active->name,58,12,495,FONT_LARGE,ST_TEXT,ST_INK,0);
        st_text("Q  Back",560,12,133,FONT_MED,ST_DIM,ST_INK,1);
    }
    else
    {
        st_text(active->name,20,12,166,FONT_LARGE,ST_TEXT,ST_INK,0);
        int count=0;
        for(struct menu *m=menus;m;m=m->next)
            if(!IS_SUBMENU(m) && (m==active || menu_has_visible_items(m))) count++;
        int pitch=MIN(41,510/MAX(1,count));
        int x=704-pitch*count+pitch/2;
        for (struct menu *m=menus;m;m=m->next)
        {
            if (IS_SUBMENU(m) || (m!=active && !menu_has_visible_items(m))) continue;
            st_symbol(m->icon,x-12,15,m==active?ST_ACCENT:COLOR_GRAY(49));
            if (m==active) bmp_fill(ST_ACCENT,x-13,49,27,4);
            x+=pitch;
        }
    }
    bmp_fill(ST_RULE,0,54,720,1);
}

static volatile int studio_art_loading;
static uint8_t *roll_data;
static unsigned studio_art_attempted;
static void st_footer(struct menu_entry *e, struct menu_display_info *info, int pos, int total)
{
    char h1[MENU_MAX_HELP_LEN], h2[MENU_MAX_HELP_LEN], page[24];
    const char *a=e->help ? menu_help_get_line(e->help,SELECTED_INDEX(e),h1) : info->help;
    const char *b=e->help && info->help[0] ? info->help :
        (e->help2 ? menu_help_get_line(e->help2,SELECTED_INDEX(e),h2) : NULL);
    int warn=info->warning[0]!=0;
    if (warn) b=info->warning;
    if (!b || !b[0])
    {
        b=e->select==studio_jump ? "SET  Open" :
          e->select==studio_readout ? "Calculated value" :
          (e->children || e->select_Q) ? "Q  Options" : "SET  Select";
    }
    if (!a || !a[0]) a="INFO  Help";
    const int roll_hint=e->select==studio_film_select && (!studio_rolls || !roll_data);
    if (studio_direct_quick && e->select==studio_jump && (unsigned)e->priv==1)
        a="SET opens Film. Use the dial there.";
    int film_lv=lv && !is_movie_mode() && !RECORDING;
    int lv_hint=film_lv && e->select==studio_film_select && e->priv;
    if (!warn && e->select==studio_jump && (unsigned)e->priv==1)
    {
        if (film_lv) b="Open Film, then press PLAY to preview.";
        else if (studio_film_lv_enabled) b="SET opens. In photo LV hold SET and turn dial.";
    }
    if (!warn && edit_mode) b="Up / Down  Adjust     SET  Done";
    if (!CURRENT_GUI_MODE && !warn && e->priv!=&studio_dash_theme)
        b="Use the arrow keys. The wheel controls the camera.";
    bmp_fill(ST_RULE,0,414,720,1);
    st_text(a,21,416,lv_hint?354:roll_hint?532:678,FONT_MED,ST_TEXT,ST_INK,0);
    if (lv_hint) st_text("PLAY  Preview",378,416,168,FONT_MED,ST_ACCENT,ST_INK,1);
    if (roll_hint) st_text("Q  Rolls",555,416,142,FONT_MED,ST_ACCENT,ST_INK,1);
    if (!audio_meters_are_drawn())
    {
        st_text(b,21,444,warn?677:564,FONT_MED,
                warn?(info->warning_level==MENU_WARN_NOT_WORKING ? COLOR_ORANGE:ST_ACCENT):ST_DIM,ST_INK,0);
        if (!warn)
        {
            snprintf(page,sizeof(page),"%02d  /  %02d",pos,total);
            st_text(page,575,444,122,FONT_MED,ST_DIM,ST_INK,1);
        }
    }
    else if (warn) {
        bmp_fill(ST_INK,0,415,720,30);
        st_text(b,21,416,678,FONT_MED,ST_ACCENT,ST_INK,0);
    }
}

#include "shelf.inc"
#include "s4_lv_hud.inc"

static void st_row(struct menu *menu, struct menu_entry *e, struct menu_display_info *info,
                   int y, int pos, int total)
{
    int sel=e->selected;
    int bg=sel?ST_ACCENT:ST_INK;
    int disabled=info->warning_level==MENU_WARN_NOT_WORKING;
    int fg=sel?COLOR_BLACK:disabled?COLOR_GRAY(52):ST_TEXT;
    int fg2=sel?COLOR_GRAY(8):ST_DIM;
    int x=29, end=682;
    if (sel)
    {
        bmp_fill(bg,14,y+1,688,40);
        bmp_fill(bg,12,y+3,692,36);
    }
    else bmp_fill(ST_RULE,24,y+42,665,1);
    if (menu->icon==ST_QUICK)
    {
        static const int symbols[]={ST_FILM,1,2,3,4,ICON_ML_FOCUS,ICON_ML_PREFS};
        unsigned idx=(unsigned)e->priv-1;
        if (e->priv==&studio_dash_theme) st_symbol(5,28,y+9,sel?COLOR_BLACK:ST_DIM);
        else if (idx<COUNT(symbols)) st_symbol(symbols[idx],28,y+9,sel?COLOR_BLACK:ST_DIM);
        else if (e->children==job_center_rows) st_symbol(2,28,y+9,sel?COLOR_BLACK:ST_DIM);
        else if (e->children==scene_rows) st_symbol(1,28,y+9,sel?COLOR_BLACK:ST_DIM);
        else st_symbol(ICON_ML_PREFS,28,y+9,sel?COLOR_BLACK:ST_DIM);
        x=70;
    }
    else if (menu->icon==ST_TOOLS)
    {
        st_text(e->select==studio_readout?"=":(e->priv==&st_base || e->priv==&st_nd)?"ND":"TL",28,y+5,48,
                FONT_MED,sel?COLOR_BLACK:ST_ACCENT,bg,0);
        x=85;
    }
    else
    {
        int enabled=info->enabled && !disabled && e->icon_type!=IT_ACTION;
        if (enabled && info->value[0]) fill_circle(30,y+21,4,sel?COLOR_BLACK:ST_ACCENT);
        else draw_circle(30,y+21,3,sel?COLOR_BLACK:COLOR_GRAY(32));
        x=51;
    }
    int sub=e->children || e->select_Q || e->icon_type==IT_SUBMENU;
    if (e->select==studio_jump || (sub && !(sel && edit_mode)))
    {
        int c=sel?COLOR_BLACK:ST_DIM;
        for(int k=0;k<2;k++){
            draw_line(678+k,y+15,684+k,y+21,c);
            draw_line(684+k,y+21,678+k,y+27,c);
        }
        end-=25;
        if (sub && e->select!=menu_open_submenu && sel)
        {
            st_text("Q",end-26,y+4,25,FONT_MED,c,bg,1);
            end-=34;
        }
    }
    if (info->rinfo[0])
    {
        int rw=menu->icon==ST_FILM?106:MIN(205,bmp_string_width(FONT_MED,info->rinfo)+2);
        st_text(info->rinfo,end-rw,y+5,rw,FONT_MED,fg2,bg,1);
        end-=rw+17;
    }
    if (info->value[0])
    {
        int valuefont = (menu->icon==ST_TOOLS || menu->icon==ICON_ML_EXPO)?FONT_LARGE:FONT_MED_LARGE;
        int vw=MIN(MAX(80,end-x-185),bmp_string_width(valuefont,info->value)+3);
        int highlight=menu->icon==ST_TOOLS ? e->select==studio_readout :
            (info->enabled && (menu->icon==ST_FILM || streq(info->value,"ON")));
        if (sel && edit_mode)
        {
            bmp_fill(ST_INK,end-vw-26,y+4,vw+36,34);
            for (int j=0;j<=4;j++)
            {
                bmp_fill(ST_ACCENT,end-vw-14-j,y+12+j,1+2*j,1);
                bmp_fill(ST_ACCENT,end-vw-14-j,y+30-j,1+2*j,1);
            }
            st_text(info->value,end-vw,y+5,vw,valuefont,ST_ACCENT,ST_INK,1);
            end-=23;
        }
        else st_text(info->value,end-vw,y+5,vw,valuefont,highlight&&!sel?ST_ACCENT:fg2,bg,1);
        end-=vw+18;
    }
    st_text(info->name,x,y+5,end-x,FONT_LARGE,fg,bg,0);
    if (sel) st_footer(e,info,pos,total);
}

#include "panel_picker.inc"

static int studio_draw_menus(struct menu *submenu)
{
    /* Leave transparent LV, customisation, precision fields and dense mode
       to their original control-specific drawing paths. */
    if (!studio_style || junkie_mode || customize_mode || menu_lv_transparent_mode) return 0;
    struct menu *m=submenu?submenu:get_selected_toplevel_menu();
    if (!m) return 0;
    if (edit_mode)
    {
        struct menu_entry *selected=get_selected_menu_entry(m);
        if (panel_picker(selected)) return 1;
        if (!selected || uses_caret_editing(selected) ||
            (m->icon!=ST_TOOLS && (selected->select || selected->choices))) return 0;
    }
    int pos=get_menu_selected_pos(m), total=get_menu_visible_count(m);
    if (!pos || !total) return 0;
    int rows=m->icon==ST_FILM ? 6 : 8;
    if (m->icon==ICON_ML_FOCUS) rows=7;
    int offset=MAX(0,MIN(m->scroll_pos,MAX(0,total-rows)));
    offset=MAX(offset,pos-rows);
    offset=MIN(offset,pos-1);
    m->scroll_pos=offset;
    bmp_fill(ST_INK,0,0,720,480);
    st_header(m,submenu!=NULL);
    if (m->icon==ST_FILM && !submenu)
    {
        if (studio_rolls && shelf_render(m)) return 1;
        /* Dial movement may outrun a cold tile load. Keep the previous
         * front frame while the redraw task resolves the new selection. */
        if (studio_rolls && (studio_art_loading || (roll_data && shelf_wait && !(studio_art_attempted&1))))
        {
            menu_redraw_cancel=1;
            menu_redraw();
            return 1;
        }
        /* A confirmed asset failure still has a working list. */
        bmp_fill(ST_INK,0,55,720,425);
        shelf_index(m,pos,total);
        return 1;
    }
    int n=0, row=0;
    for (struct menu_entry *e=m->children; e && row<rows; e=e->next)
    {
        if (!is_visible(e)) continue;
        if (n++<offset) continue;
        int y=ST_TOP+row*ST_ROW_H;
        struct menu_display_info info;
        entry_default_display_info(e,&info);
        icon_drawn=0;
        info.x=26; info.y=y+5; info.x_val=360;
        info.can_custom_draw=m!=my_menu && m!=mod_menu;
        if (e->update) e->update(e,&info);
        if (info.custom_drawing==CUSTOM_DRAW_THIS_MENU) return 1;
        if (info.custom_drawing==CUSTOM_DRAW_DO_NOT_DRAW) {menu_redraw_cancel=1; return 1;}
        if (info.custom_drawing==CUSTOM_DRAW_DISABLE) st_row(m,e,&info,y,pos,total);
        row++;
    }
    if (total>rows)
    {
        int height=rows*ST_ROW_H;
        int thumb=MAX(8,height*rows/total);
        bmp_fill(ST_RULE,712,ST_TOP,3,height);
        bmp_fill(ST_ACCENT,712,ST_TOP+(height-thumb)*offset/(total-rows),3,thumb);
    }
    return 1;
}
