/* SPDX-License-Identifier: GPL-2.0-or-later
 * Full-screen photograph with optional reversible BMP controls. */
static int pv_level,pv_x,pv_y,pv_ui,pv_kind;
static char pv_exposure[80];
static void pv_box(int x,int y,int w,int h,int c,int t)
{
    bmp_fill(c,x,y,w,t);bmp_fill(c,x,y+h-t,w,t);
    bmp_fill(c,x,y,t,h);bmp_fill(c,x+w-t,y,t,h);
}
static void pview_label(const struct pview_item *it,int pos)
{
    unsigned ink=COLOR_YELLOW,dim=COLOR_GRAY(65),rail=COLOR_GRAY(6);
    int z=pv_level;
    if (!pview_bmp) bmp_fill(COLOR_EMPTY,0,0,720,480);
    if (pv_ui==2 && z>=0 && pv_kind!=4 && pv_kind!=1) return;
    bmp_fill(COLOR_BLACK,0,0,720,24);
    bmp_fill(COLOR_BLACK,0,456,720,24);
    if (z<0)
    {
        bmp_fill(rail,0,24,36,432);
        bmp_fill(rail,684,24,36,432);
        for (int j=0;j<12;j++)
        {
            int c=j==pos*12/pview_count ? ink:COLOR_GRAY(26);
            bmp_fill(c,13,36+36*j,10,11);
            bmp_fill(c,697,36+36*j,10,11);
        }
    }
    int small=FONT(FONT_SMALL,COLOR_WHITE,COLOR_BLACK);
    int txt=FONT(FONT_MED,COLOR_WHITE,COLOR_BLACK);
    int warm=FONT(FONT_MED,ink,COLOR_BLACK);
    bmp_fill(COLOR_RED,8,5,6,14);
    bmp_fill(COLOR_ORANGE,16,5,6,14);
    bmp_fill(ink,24,5,6,14);
    const char *title=z<0?"Contact sheet":it->id?"Film gallery":"Photo album";
    bmp_printf(warm,39,0,"%s",rbf_translate(title));
    if (pv_kind==4) bmp_printf(warm,204,0,"%s",rbf_translate("Image unavailable"));
    else if (z>0)
        bmp_printf(txt,198,0,"%s   %s",z==3?"1:1":z==2?"4x":"2x",rbf_translate("Native detail"));
    else if (pv_kind==1) bmp_printf(txt,212,0,"%s",rbf_translate("Fast film"));
    else if (z>=0) bmp_printf(txt,183,0,"%s",it->id?studio_film_stock[it->id].name:it->path+17);
    else bmp_printf(txt,218,0,"%s",it->path+17);
    if (pview_bmp) bmp_printf(FONT(FONT_SMALL,dim,COLOR_BLACK),496,6,"BMP");
    bmp_printf(warm,572,0,"%03d / %03d",pos+1,pview_count);
    if (z<0)
    {
        int base=pos-pos%9;
        for (int i=0;i<9;i++)
        {
            int x=36+i%3*216,y=24+i/3*144;
            int sel=pos==base+i;
            pv_box(x,y,216,144,sel?ink:COLOR_BLACK,3);
            if (base+i>=pview_count) continue;
            struct pview_item ref=pv_item(base+i,pview_total,0);
            bmp_fill(COLOR_BLACK,x+4,y+122,51,17);
            char number[5]={0};
            memcpy(number,ref.path+21,4);
            bmp_printf(FONT(FONT_SMALL,sel?ink:COLOR_WHITE,COLOR_BLACK),x+9,y+124,"%s",number);
        }
    }
    if (z>0 && pv_kind!=4)
    {
        int x=591,y=35,w=78,h=52;
        bmp_fill(COLOR_BLACK,x-3,y-3,w+6,h+6);
        pv_box(x,y,w,h,dim,1);
        int rx=z==3?360:2592>>z,ry=z==3?240:1728>>z;
        pv_box(x+(2592+pv_x-rx)*w/5184,y+(1728+pv_y-ry)*h/3456,
               2*rx*w/5184,2*ry*h/3456,ink,2);
    }
    bmp_printf(small,9,462,"%s",it->path+17);
    const char *hints=z<0?"Grid hints":z>0?"Zoom hints":"Gallery hints";
    if (pv_ui==1 && z>=0) bmp_printf(txt,161,456,"%s",pv_exposure);
    else bmp_printf(txt,163,456,"%s",rbf_translate(hints));
    bmp_printf(FONT(FONT_MED,dim,COLOR_BLACK),579,456,"%s",rbf_translate("Canon playback"));
}
