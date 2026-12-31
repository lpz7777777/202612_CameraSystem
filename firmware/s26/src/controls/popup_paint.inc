/* SPDX-License-Identifier: GPL-2.0-or-later
 * 700D.115 Studio S10. Owner: dashboard presenter inside BMP_LOCK.
 * Reuse the loaded S9 masks and artwork. No allocations or file access.
 * Rows 0..53 always use the original status bar. Rows 255..479 are an
 * independently repaintable band, including both Q and direct selectors. */

struct pop_colors {
    int paper, line, accent, dim, tile, selected;
};

static struct pop_colors pop_inks(const struct dash_data *d)
{
    if (d->theme == PANEL_RIDGE)
        return (struct pop_colors){ PN_SKY, PN_ICE, COLOR_YELLOW, PN_ICE, PN_SKY, PN_SKY };
    if (d->theme == PANEL_ROLL)
        return (struct pop_colors){ COLOR_BLACK, PN_LIGHT, COLOR_YELLOW, PN_LIGHT, COLOR_BLACK, COLOR_YELLOW };
    return (struct pop_colors){ COLOR_BLACK, PN_RULE, COLOR_ORANGE, PN_LIGHT, COLOR_GRAY(4), COLOR_GRAY(7) };
}

static const char *pop_caption(int id)
{
    static const char *const titles[POP_COUNT] = {
        [POP_ISO]="ISO speed", [POP_WB]="White Balance", [POP_AF]="Autofocus",
        [POP_QUALITY]="Image quality", [POP_DRIVE]="Drive mode", [POP_EC]="Exposure Compensation",
        [POP_STYLE]="Picture Style", [POP_AV]="Aperture", [POP_TV]="Shutter"
    };
    return titles[id];
}

/* The exact aperture shown on a proposed, as yet unconfirmed, dial stop.
 * Only the iris illustration uses this conversion, never the lens driver. */
static int pop_iris_hint(const char *name, int fallback)
{
    if (*name=='F' || *name=='f') name++;
    int av=0;
    while (*name>='0' && *name<='9' && av<100) av=av*10+(*name++-'0');
    if (!av || av>99) return fallback;
    return av*10+((*name=='.' && name[1]>='0' && name[1]<='9') ? name[1]-'0' : 0);
}

/* Shrink the just-drawn top-left sprite in place, left-to-right and
 * top-to-bottom. The input area fits entirely on the private canvas.
 * Source indices never trail the destination. No second scratch bitmap. */
static void pop_reduce(int x, int y, int w, int h, int tw, int th)
{
    uint8_t *base=bmp_vram()+y*BMPPITCH+x;
    int sx=(w<<16)/tw, sy=(h<<16)/th;
    for (int j=0, v=sy/2; j<th; ++j, v+=sy)
    {
        uint8_t *dst=base+j*BMPPITCH;
        const uint8_t *src=base+(v>>16)*BMPPITCH;
        for (int i=0, u=sx/2; i<tw; ++i,u+=sx) dst[i]=src[u>>16];
    }
    panel_rect(x+tw,y,w-tw,th,COLOR_BLACK);
    panel_rect(x,y+th,w,h-th,COLOR_BLACK);
}

static void pop_chevrons(int cx,int y,int radius,int ink)
{
    for (int dir=-1; dir<=1; dir+=2)
        for (int j=-10; j<=10; j++)
            panel_rect(cx+dir*(radius-ABS(j))-1,y+j,4,1,ink);
}

static void pop_box(int x,int y,int w,int h,int stroke,int line,int bg)
{
    panel_pill(x,y,w,h,line);
    panel_pill(x+stroke,y+stroke,w-2*stroke,h-2*stroke,bg);
}

static void pop_tricolor(int cx,int y,int stock)
{
    for (int i=0; i<3; ++i)
        for (int row=0; row<12; ++row)
            panel_rect(cx-52+i*39-row,y+row,36,1,panel_colors[stock].strip[i]);
}

/* Three compact summaries share the same geometry in Q1 and Q2, including
 * the direct-picker case. Keep the header tied to committed Canon values. */
static void pop_summary(const struct dash_data *d,int grid,int id,int index)
{
    struct pop_colors c=pop_inks(d);
    int field=id==POP_AV ? 1 : id==POP_TV ? 0 : id==POP_ISO && !grid ? 2 : -1;
    char buf[3][20];
    for (int i=0;i<3;i++) panel_value(d,i,buf[i],sizeof(buf[i]));
    if (!grid && field>=0 && index>=0 && index<pop_count(id))
    {
        /* The large numeric face uses uppercase AUTO and Canon's seconds mark. */
        const char *s=pop_name(id,index);
        snprintf(buf[field],sizeof(buf[field]),"%s",field==2 && streq(s,"Auto")?"AUTO":s);
        int len=strlen(buf[field]);
        if (field==0 && len>0 && buf[0][len-1]=='s') buf[0][len-1]='"';
    }
    panel_rect(0,0,720,255,c.paper);
    panel_header(d);
    if (d->theme==PANEL_IRIS)
    {
        int av=field==1 && !grid ? pop_iris_hint(buf[1],d->av) : d->av;
        panel_iris_blit(av,86,57);
        pop_reduce(86,57,260,260,152,152);
        panel_type(162,121,field==1?89:107,30,0,c.accent,c.paper,buf[1]);
        if (field==1) pop_chevrons(162,136,58,c.accent);
        for (int j=0;j<2;j++)
        {
            int n=j*2, y=61+j*76;
            if (field==n) pop_box(313,y,381,72,3,c.accent,c.paper);
            panel_label(396,y+36,136,1,PN_LIGHT,n?"ISO":"Shutter");
            panel_type(672,y+13,205,45,1,field==n?c.accent:COLOR_WHITE,c.paper,buf[n]);
        }
        panel_rect(62,237,597,2,COLOR_WHITE);
        for (int j=-9;j<=9;j++)
        {
            int x=360+j*33, big=j%3==0;
            panel_rect(x-1,big?229:233,big?3:1,big?9:5,COLOR_WHITE);
            if (big)
            {
                char v[6];
                snprintf(v,sizeof(v),"%s%d",j>0?"+":"",j/3);
                panel_type(x,213,40,13,0,PN_LIGHT,c.paper,v);
            }
        }
        int ae=d->ae;
        if (!grid && id==POP_EC)
        {
            const struct pop_option *opt;
            pop_find(POP_EC,index,&opt,0);
            if (opt) ae=opt->raw;
        }
        int p=360+COERCE(ae,-24,24)*99/8;
        if (ABS(ae)>24)
            for (int j=0;j<7;j++) panel_rect(ae>0?679+j:41-j,231+j,1,13-2*j,c.accent);
        for (int j=0;j<10;j++) panel_rect(p-j,239+j,j*2+1,1,c.accent);
    }
    else if (d->theme==PANEL_ROLL)
    {
        int stock=panel_stock(d);
        const struct panel_paint *paint=&panel_colors[stock];
        panel_blit(11+stock,42,57);
        pop_reduce(42,57,224,240,142,152);
        panel_film_title(d,113,211,205,18,COLOR_WHITE,COLOR_BLACK);
        pop_tricolor(114,235,stock);
        panel_rect(226,65,1,180,PN_RULE);
        for (int n=0; n<3; ++n)
        {
            int y=61+n*63;
            int ink=n==1?paint->ink:COLOR_WHITE;
            int bg=n==1?paint->bar:COLOR_BLACK;
            if (field==n) { bg=COLOR_YELLOW; ink=COLOR_BLACK; }
            if (bg!=COLOR_BLACK) panel_pill(244,y,463,59,bg);
            panel_label(331,y+29,145,1,ink,n==0?"Shutter":n==1?"Aperture":"ISO");
            panel_type(566,y+8,field==n?185:220,43,0,ink,bg,buf[n]);
            if (field==n) pop_chevrons(566,y+30,121,ink);
        }
    }
    else
    {
        for (int n=0;n<3;++n)
        {
            int x=120+n*240;
            panel_label(x,70,205,0,PN_ICE,n==0?"Shutter":n==1?"Aperture":"ISO");
            if (field==n) pop_box(x-109,85,218,65,3,c.accent,c.paper);
            panel_type(x,94,field==n?156:212,46,0,COLOR_WHITE,c.paper,buf[n]);
            if (field==n) pop_chevrons(x,117,92,c.accent);
            else if (field<0 && ((d->mode==SHOOTMODE_AV && n==1) ||
                                 (d->mode==SHOOTMODE_TV && n==0)))
                panel_rect(x-62,146,124,3,c.accent);
        }
        panel_blit(22,0,151);
    }
}

static void pop_target(int x,int y,int r,int ink)
{
    for (int dx=-1;dx<=1;dx+=2)
        for (int dy=-1;dy<=1;dy+=2)
        {
            panel_rect(x+dx*r-1,y+dy*r-(dy>0?r/2:0),3,r/2+1,ink);
            panel_rect(x+dx*r-(dx>0?r/2:0),y+dy*r-1,r/2+1,3,ink);
        }
}

static void pop_burst(int x,int y,int n,int ink,int paper)
{
    int frames=n==1 || n==4 ? 3 : 1;
    for (int i=frames-1;i>=0;i--)
    {
        int off=(2*i-frames+1)*3;
        pop_box(x-19+off,y-14+off,38,28,3,ink,paper);
    }
}

static void pop_meter_icon(int x,int y,int ink,int paper)
{
    pop_box(x-16,y-16,33,33,2,ink,paper);
    for (int i=0;i<28;i++) panel_rect(x-12+i,y+14-i,27-i,1,ink);
    panel_rect(x-12,y-8,11,3,ink);
    panel_rect(x-8,y-12,3,11,ink);
    panel_rect(x+2,y+6,11,3,paper);
}

static void pop_chip(int cx,int cy,int w,int ink,int bg,const char *text)
{
    panel_pill(cx-w/2,cy-14,w,28,ink);
    panel_type(cx,cy-8,w-8,16,0,bg,ink,text);
}

static const char *pop_description(int id,int n);

static void pop_grid(const struct dash_data *d,int id)
{
    struct pop_colors c=pop_inks(d);
    for (int p=0;p<6;p++)
    {
        int x=15+233*(p%3), y=260+87*(p/3), cy=y+40;
        int i=pop_field(p);
        int active=i==id;
        int tile=active?c.selected:c.tile;
        int ink=active?(d->theme==PANEL_ROLL?COLOR_BLACK:c.accent):COLOR_WHITE;
        int cur=pop_current(i);
        const char *s=pop_name(i,cur);
        pop_box(x,y,224,80,active?4:1,active?c.accent:c.line,tile);
        if (i==POP_ISO || i==POP_WB)
        {
            pop_chip(x+49,cy,60,ink,tile,i==POP_ISO?"ISO":"WB");
            if (i==POP_WB && d->lang && rbf_language_available())
                panel_label(x+148,cy,129,1,ink,pop_description(i,cur));
            else panel_type(x+148,cy-13,116,26,0,ink,tile,s);
        }
        else if (i==POP_STYLE)
        {
            pop_chip(x+49,cy,60,ink,tile,"PS");
            panel_label(x+147,cy,123,1,ink,pop_description(i,cur));
        }
        else if (i==POP_AF)
        {
            pop_target(x+42,cy,16,ink);
            panel_type(x+140,cy-11,139,22,0,ink,tile,s);
        }
        else if (i==POP_QUALITY)
        {
            pop_chip(x+112,cy,131,ink,tile,s);
        }
        else if (i==POP_DRIVE)
        {
            pop_burst(x+46,cy,cur,ink,tile);
            if (cur==0 || cur==1)
                panel_label(x+147,cy,121,1,ink,cur?"Burst":"Single shot");
            else panel_type(x+147,cy-10,121,21,0,ink,tile,s);
        }
        else
        {
            pop_meter_icon(x+47,cy,ink,tile);
            panel_type(x+144,cy-13,123,26,0,ink,tile,s);
        }
    }
}

/* Small high-contrast glyphs, drawn in the ink of their own tile. */
static void pop_wb_icon(int cx,int y,int n,int ink,int bg)
{
    switch (n)
    {
        case 0: pop_chip(cx,y,64,ink,bg,"AWB"); break;
        case 1:
            fill_circle(cx,y,11,ink);
            for (int j=-1;j<=1;j+=2)
            {
                panel_rect(cx-1,y+j*20-4,3,9,ink);
                panel_rect(cx+j*20-4,y-1,9,3,ink);
                for (int k=-1;k<=1;k+=2)
                    for (int a=11;a<18;a++) panel_rect(cx+j*a-1,y+k*a-1,3,3,ink);
            }
            break;
        case 2:
            fill_circle(cx-15,y+2,10,ink);
            fill_circle(cx-2,y-5,15,ink);
            fill_circle(cx+14,y,12,ink);
            panel_rect(cx-15,y,30,13,ink);
            break;
        case 3:
            for (int i=0;i<20;i++) panel_rect(cx-5-i,y-21+i,1+i*2,1,ink);
            panel_rect(cx-20,y-1,30,19,ink);
            panel_rect(cx-10,y+1,10,17,bg);
            for (int i=0;i<14;i++)
                for (int j=0;j<3;j++)
                    panel_rect(cx+13+i,y-13+i+9*j,3,2,ink);
            break;
        case 4:
            fill_circle(cx,y-7,13,ink);
            panel_rect(cx-7,y,15,10,ink);
            panel_rect(cx-6,y+13,13,3,ink); panel_rect(cx-4,y+18,9,3,ink);
            for (int j=-1;j<=1;j+=2)
            {
                panel_rect(cx+j*21-4,y-7,9,2,ink);
                for(int k=-1;k<=1;k+=2)
                    for(int t=0;t<6;t++) panel_rect(cx+j*(14+t),y-6+k*(10+t),2,2,ink);
            }
            break;
        case 5:
            pop_box(cx-25,y-6,50,13,4,ink,bg);
            for (int j=-2;j<=2;j++)
                for (int k=-1;k<=1;k+=2)
                    draw_line(cx+9*j,y+k*11,cx+11*j,y+k*19,ink);
            break;
        case 6:
            for (int j=0;j<23;j++)
            {
                panel_rect(cx-11+6-j/2,y-21+j,18,1,ink);
                panel_rect(cx-5+j/2,y+1-j,1,1,ink);
                panel_rect(cx-6+j/5,y+1+j,MAX(1,20-j),1,ink);
            }
            break;
        default: pop_target(cx,y,20,ink); fill_circle(cx,y,7,ink); break;
    }
}

static void pop_drive_icon(int cx,int y,int n,int ink,int bg)
{
    if (n<2) { pop_burst(cx,y,n,ink,bg); return; }
    int x=cx-23;
    fill_circle(x,y,17,ink);
    fill_circle(x,y,14,bg);
    panel_rect(x-4,y-22,9,4,ink);
    for(int j=0;j<=10;j++) panel_rect(x-j-1,y-j-1,3,3,ink);
    fill_circle(x,y,2,ink);
    if (n==4) pop_burst(cx+21,y,1,ink,bg);
    else panel_type(cx+20,y-10,39,20,0,ink,bg,n==2?"10s":"2s");
}

/* Original miniature landscape and profile marks for the picture styles.
 * All are bounded within 128x49, so changing from a long English name
 * to a short Chinese name never shifts the illustration. */
static void pop_style_icon(int cx,int y,int n,int theme,int ink,int bg)
{
    int sky=theme==PANEL_RIDGE ? COLOR_LIGHT_BLUE:COLOR_GRAY(50);
    int light=theme==PANEL_RIDGE ? PN_ICE : COLOR_GRAY(80);
    int dark=theme==PANEL_RIDGE ? PN_SKY:COLOR_GRAY(17);
    if (n>=6)
    {
        pop_chip(cx,y,82,ink,bg,n==6?"AUTO":n==7?"U1":n==8?"U2":"U3");
        return;
    }
    panel_pill(cx-66,y-24,132,49,sky);
    if (n==1)
    {
        /* The neck, nose and tied hair read distinctly at LCD size. */
        for (int i=0;i<18;i++) panel_rect(cx-66,y+4+i,132,1,light);
        int k=theme==PANEL_RIDGE?PN_SKY:COLOR_BLACK;
        fill_circle(cx,y-6,15,k);
        fill_circle(cx-7,y+1,9,k);
        fill_circle(cx+17,y-10,6,k);
        for(int i=0;i<7;i++) panel_rect(cx-15-i,y-4+i,10,1,k);
        for(int i=0;i<21;i++) panel_rect(cx+14+i/3,y-8+i,MAX(2,12-i/2),1,k);
        panel_rect(cx-6,y+7,13,10,k);
        for(int i=0;i<10;i++) panel_rect(cx-6-i*2,y+15+i,13+i*4,1,k);
    }
    else if (n==3)
    {
        panel_pill(cx-66,y-24,132,49,COLOR_GRAY(80));
        panel_rect(cx-66,y+19,132,3,COLOR_GRAY(26));
        for(int j=-2;j<=2;j++)
        {
            int x=cx+j*26;
            panel_rect(x-13,y-11,26,8,COLOR_GRAY(12));
            panel_rect(x-13,y-5,4,27,COLOR_GRAY(12));
            for(int k=0;k<3;k++) draw_circle(x+2,y+9,12+k,COLOR_GRAY(12));
            panel_rect(x-11,y+9,24,10,COLOR_GRAY(80));
            panel_rect(x-13,y,5,22,COLOR_GRAY(12));
        }
    }
    else if (n==4 || n==5)
    {
        for (int i=0;i<5;i++)
            panel_rect(cx-54+i*22,y-14,20,28,n==4?COLOR_GRAY(12+18*i):
                ((const int[]){COLOR_DARK_RED,COLOR_ORANGE,COLOR_YELLOW,COLOR_GREEN1,PN_ICE})[i]);
    }
    else
    {
        fill_circle(cx+(n==0?37:-43),y-10,7,theme==PANEL_RIDGE?COLOR_YELLOW:COLOR_WHITE);
        for (int x=-63;x<=63;x++)
        {
            int peak=ABS(x-(n==2?12:-9));
            int ridge=MIN(-20+peak,MIN(0+ABS(x+39)/2,-3+ABS(x-45)/2));
            panel_rect(cx+x,y+ridge,1,23-ridge,dark);
            if (peak<15) panel_rect(cx+x,y-20+peak,1,MAX(1,11-peak/2+(x&3)),COLOR_WHITE);
            else if (peak<25) panel_rect(cx+x,y+ridge,1,3,light);
        }
        if (n==2)
            for(int t=0;t<4;t++)
                for (int row=0;row<18;row++)
                    panel_rect(cx-58+14*t-row/3,y+2+row,1+2*(row/3),1,COLOR_BLACK);
    }
}

static const char *pop_description(int id,int n)
{
    static const char *const wb[]={"AWB","Daylight","Cloudy","Shade","Tungsten","Fluorescent","Flash","Custom"};
    static const char *const drive[]={"Single shot","Burst","Self-timer 10s","Self-timer 2s","Self-timer burst"};
    static const char *const style[]={"Standard","Portrait","Landscape","Monochrome","Neutral",
                                      "Faithful","Auto","User 1","User 2","User 3"};
    if (id==POP_WB && (unsigned)n<COUNT(wb)) return wb[n];
    if (id==POP_DRIVE && (unsigned)n<COUNT(drive)) return drive[n];
    if (id==POP_STYLE && (unsigned)n<COUNT(style)) return style[n];
    return pop_name(id,n);
}

static void pop_options(const struct dash_data *d,int id,int index,int total)
{
    struct pop_colors c=pop_inks(d);
    int slots=MIN(total,id==POP_STYLE?4:id==POP_WB?6:5);
    int start=COERCE(index-slots/2,0,total-slots);
    int pitch=644/slots;
    for (int j=0;j<slots;j++)
    {
        int n=j+start;
        int active=index==n;
        int x=38+j*pitch, cx=x+pitch/2;
        int tile=active?c.selected:c.tile;
        int ink=active?(d->theme==PANEL_ROLL?COLOR_BLACK:c.accent):COLOR_WHITE;
        if (active || d->theme==PANEL_ROLL || id==POP_STYLE || id==POP_QUALITY)
            pop_box(x+4,312,pitch-8,97,active?4:1,active?c.accent:c.line,tile);
        else if (j>0 && index!=n-1)
            panel_rect(x,323,1,75,c.line);
        if (id==POP_WB) pop_wb_icon(cx,360,n,ink,tile);
        else if (id==POP_DRIVE) pop_drive_icon(cx,360,n,ink,tile);
        else if (id==POP_STYLE)
        {
            pop_style_icon(cx,345,n,d->theme,ink,tile);
            panel_label(cx,387,pitch-22,1,ink,pop_description(id,n));
        }
        else if (id==POP_AF)
        {
            pop_target(cx,342,17,ink);
            if (n==1) { panel_rect(cx-7,341,15,3,ink); panel_rect(cx-1,335,3,15,ink); }
            if (n==2) for(int k=-1;k<=1;k++) panel_rect(cx+8*k-2,340,5,5,ink);
            panel_type(cx,371,pitch-30,22,0,ink,tile,pop_name(id,n));
        }
        else panel_type(cx,347,pitch-30,26,0,ink,tile,pop_name(id,n));
        if (active && d->theme==PANEL_RIDGE)
            for (int r=0;r<10;r++) panel_rect(cx-r,411+r,1+r*2,1,c.accent);
    }
    if (start>0) for(int y=-7;y<=7;y++) panel_rect((d->theme==PANEL_ROLL?23:26)+ABS(y),358+y,3,1,d->theme==PANEL_ROLL?COLOR_BLACK:c.accent);
    if (start+slots<total) for(int y=-7;y<=7;y++) panel_rect(690-ABS(y),358+y,3,1,c.accent);
}

static void pop_scale(const struct dash_data *d,int id,int index,int total)
{
    struct pop_colors c=pop_inks(d);
    int slots=MIN(total,5), start=COERCE(index-slots/2,0,total-slots);
    int pitch=650/slots;
    int center=360-(slots-1)*pitch/2;
    panel_rect(41,397,638,2,c.line);
    for (int j=0;j<slots;j++)
    {
        int n=start+j, cx=center+j*pitch;
        const char *s=pop_name(id,n);
        if (id==POP_AV && *s=='F') s++;
        int active=n==index, ink=active?c.accent:COLOR_WHITE;
        int h=active?37:27;
        if (id==POP_ISO || id==POP_TV) h=MIN(h,29);
        panel_type(cx,359-h,pitch-13,h,0,ink,c.paper,s);
        panel_rect(cx-2,active?368:376,4,active?31:23,ink);
        if (j+1<slots)
            for(int k=1;k<5;k++) panel_rect(cx+k*pitch/5,386,2,12,c.line);
        if (active)
            for(int r=0;r<14;r++) panel_rect(cx-r,399+r,1+2*r,1,c.accent);
    }
}

static void pop_controls(const struct dash_data *d,int grid,int id,int status)
{
    struct pop_colors c=pop_inks(d);
    int ink=d->theme==PANEL_RIDGE?PN_ICE:COLOR_WHITE;
    if (grid || (status!=4 && status!=1))
    {
        pop_chip(59,456,74,ink,c.paper,"SET");
        panel_label(169,456,136,1,ink,grid?"Select":status==3?"Canon settings":"Confirm");
    }
    pop_chip(560,456,93,ink,c.paper,grid?"Q":"MENU");
    panel_label(657,456,88,1,ink,grid?"Exit":"Back");
    if (!grid && (status==1 || status==2 || status==4))
    {
        panel_label(360,456,230,1,c.accent,
                    status==1?"Saving":status==2?"Not applied":"Not available");
    }
    else if (d->theme==PANEL_ROLL) pop_tricolor(360,450,panel_stock(d));
    else if (grid || status!=3) panel_label(360,456,230,0,c.dim,grid?pop_caption(id):"Dial to adjust");
}

static void pop_paint_lower(const struct dash_data *d,int grid,int id,int index,int status)
{
    if (!panel_data || (unsigned)id>=POP_COUNT || d->theme<PANEL_IRIS || d->theme>PANEL_RIDGE) return;
    struct pop_colors c=pop_inks(d);
    panel_rect(0,255,720,225,c.paper);
    if (grid) pop_grid(d,id);
    else
    {
        int total=pop_count(id);
        int roll=d->theme==PANEL_ROLL;
        int ink=roll?COLOR_BLACK:COLOR_WHITE;
        int desc_ink=roll?COLOR_BLACK:c.accent;
        if (index<0 || index>=total) index=-1;
        if (roll)
        {
            pop_box(12,260,696,171,2,c.accent,c.paper);
            panel_rect(14,262,692,40,c.accent);
            panel_rect(14,262,20,167,c.accent);
            for(int i=0;i<6;i++) panel_pill(18,269+i*28,11,13,COLOR_BLACK);
        }
        else if (d->theme==PANEL_IRIS)
        {
            pop_box(14,260,692,171,1,c.line,c.paper);
            panel_rect(30,269,5,26,c.accent);
            panel_rect(44,301,632,1,c.line);
        }
        else
        {
            panel_rect(294,281,128,1,c.line);
            panel_rect(28,430,664,1,c.line);
        }
        panel_label(164,282,248,1,ink,pop_caption(id));
        panel_label(550,282,240,1,desc_ink,pop_description(id,index));
        if (!total) panel_label(360,358,420,1,c.dim,"Not available");
        else if (id==POP_ISO || id==POP_AV || id==POP_TV || id==POP_EC)
            pop_scale(d,id,index,total);
        else pop_options(d,id,index,total);
    }
    pop_controls(d,grid,id,status);
}

static void pop_paint(const struct dash_data *d,int grid,int id,int index,int status)
{
    if (!panel_data || (unsigned)id>=POP_COUNT || d->theme<PANEL_IRIS || d->theme>PANEL_RIDGE) return;
    pop_summary(d,grid,id,index);
    pop_paint_lower(d,grid,id,index,status);
}
