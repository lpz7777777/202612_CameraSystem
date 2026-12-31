/* EOS 700D 1.1.5, Studio S8. Included once in shoot.c via dashboard.inc.
 * GPL-2.0-or-later. All coordinates are in the internal 720x480 LCD crop.
 * No drawing from GUI/property handlers. Reuse the dashboard's idle surface. */
extern int studio_dash_theme;
enum { PANEL_CLASSIC, PANEL_IRIS, PANEL_ROLL, PANEL_RIDGE };
struct panel_mask { uint32_t offset; uint8_t width; };
#include "panel_meta.h"

static const uint8_t *panel_data;
#define PN_SKY COLOR_BLUE
#define PN_ICE 10
#define PN_RULE COLOR_GRAY(35)
#define PN_LIGHT COLOR_GRAY(77)

#include "themes.inc"

static int panel_selected(void)
{
    int theme = studio_dash_theme;
    return panel_data && theme >= PANEL_IRIS && theme <= PANEL_RIDGE && panel_art[theme] ? theme : PANEL_CLASSIC;
}

static void panel_blit(unsigned index, int x, int y)
{
    if (!panel_data || index >= COUNT(panel_offsets)-1) return;
    if (index < 11) index = 0;
    int w = index < 11 ? 260 : index < 22 ? 224 : 720;
    int h = index < 11 ? 260 : index < 22 ? 240 : 120;
    if (x < 0 || y < 0 || x+w > 720 || y+h > 480) return;
    int group = index < 11 ? PANEL_IRIS : index < 22 ? PANEL_ROLL : PANEL_RIDGE;
    if (!panel_art[group]) return;
    unsigned base = group == PANEL_IRIS ? 0 : group == PANEL_ROLL ? ART_C : ART_E;
    const uint8_t *p = panel_art[group] + (panel_offsets[index]-base);
    const uint8_t *end = panel_art[group] + (panel_offsets[index+1]-base);
    uint8_t *dst = bmp_vram() + y*BMPPITCH + x;
    for (int row=0; row<h; ++row, dst+=BMPPITCH)
    {
        for (int i=0; i<w; )
        {
            if (p >= end) return;
            unsigned code = *p++;
            int len = code & 127;
            if (len == 0 || i+len>w || end-p < (code&128 ? len : 1)) return;
            if (code & 128) { memcpy(dst+i, p, len); p+=len; }
            else memset(dst+i, *p++, len);
            i+=len;
        }
    }
}

/* Narrow rules and short runs must not touch a neighbouring update cell. */
static void panel_rect(int x, int y, int w, int h, int color)
{
    if (x<0 || y<0 || w<1 || h<1 || x+w>720 || y+h>480) return;
    uint8_t *p = bmp_vram() + y*BMPPITCH + x;
    for (int i=0; i<h; i++,p+=BMPPITCH) memset(p,color,w);
}

static void panel_pill(int x, int y, int w, int h, int fill)
{
    panel_rect(x+3,y,w-6,h,fill);
    panel_rect(x+1,y+1,2,h-2,fill);
    panel_rect(x+w-3,y+1,2,h-2,fill);
    panel_rect(x,y+3,1,h-6,fill);
    panel_rect(x+w-1,y+3,1,h-6,fill);
}

/* Latin and numerals. Fixed-point scaling with 4-bit coverage, no scratch
 * band, allocations or divisions in the inner loop. Fallback for ML icons. */
static void panel_type(int x, int y, int limit, int height, int align, int ink,
                       int paper, const char *text)
{
    int big = height > 29;
    const struct panel_mask *face = big ? panel_large : panel_small;
    int cap = big ? 84 : 24;
    int rows = big ? height : height+height/4;
    int length = 0, sum = 0;
    const unsigned char *s = (const unsigned char *)text;
    while (s[length] && length < 30)
    {
        unsigned c = s[length++];
        if (c != ' ' && (c >= 128 || !face[c].width))
        {
            int f = height>=26 ? FONT_LARGE : FONT_MED;
            bmp_printf(DASH_TXT(f,ink) | FONT_TEXT_WIDTH(limit) |
                       (align==0 ? FONT_ALIGN_CENTER : align>0 ? FONT_ALIGN_RIGHT : 0),
                       x, MAX(0,y+(height-fontspec_height(f))/2), "%s", text);
            return;
        }
        sum += c==' ' ? cap/3 : face[c].width;
    }
    if (!length || !sum || y<0 || y+rows>480) return;
    int gap = MAX(1, height/16);
    int extra = gap*(length-1);
    int target = MIN(limit-extra, (sum*height*(big?91:100))/(cap*100));
    if (target < length) return;
    int width = target + extra;
    x -= align==0 ? width/2 : align>0 ? width : 0;
    if (x<0 || x+width>720) return;
    int sy = (cap<<16)/height;
    uint8_t tones[16];
    for (int i=0; i<16; ++i)
    {
        if (ink==COLOR_WHITE && paper==COLOR_BLACK)
            tones[i] = i==15 ? COLOR_WHITE : COLOR_GRAY(i*100/15);
        else if (ink==COLOR_WHITE && paper==PN_SKY)
            tones[i] = i>=13 ? COLOR_WHITE : i>=10 ? 71 : i>=7 ? 64 : i>=4 ? COLOR_GRAY(41) : PN_SKY;
        else tones[i] = ink;
    }
    int threshold = (ink==COLOR_WHITE && (paper==COLOR_BLACK || paper==PN_SKY)) ? 1 : 7;
    uint8_t *surface = bmp_vram()+y*BMPPITCH;
    int advance=0, used=0;
    for (int i=0; i<length; i++)
    {
        unsigned c = s[i];
        advance += c==' ' ? cap/3 : face[c].width;
        int next = (target*advance+sum/2)/sum;
        int w = next-used;
        used = next;
        if (c!=' ' && w>0)
        {
            const uint8_t *src = panel_data + (face[c].offset - ART_FACE);
            int pitch = (face[c].width+1)/2;
            int sx = (face[c].width<<16)/w;
            int col = x;
            for (int ry=0, py=sy/2; ry<rows; ++ry, py+=sy)
            {
                const uint8_t *line = src+(py>>16)*pitch;
                uint8_t *dst = surface+ry*BMPPITCH+col;
                for (int rx=0, px=sx/2; rx<w; ++rx, px+=sx)
                {
                    int j = px>>16;
                    int v = (j&1) ? line[j>>1]&15 : line[j>>1]>>4;
                    if (v>=threshold) dst[rx] = tones[v];
                }
            }
        }
        x+=w+gap;
    }
}

static void panel_label(int cx, int cy, int limit, int large, int color, const char *text)
{
    text = rbf_translate(text);
    int f = large ? FONT_LARGE : FONT_MED;
    if (bmp_string_width(f,text)>limit) f=FONT_MED;
    if (bmp_string_width(f,text)>limit && (unsigned char)text[0]<128)
    {
        panel_type(cx,cy-8,limit,15,0,color,-1,text);
        return;
    }
    if (bmp_string_width(f,text)>limit) f=FONT_MONO_20;
    bmp_printf(DASH_TXT(f,color) | FONT_TEXT_WIDTH(limit) | FONT_ALIGN_CENTER,
               cx, cy-fontspec_height(f)/2, "%s", text);
    if (large && (unsigned char)text[0]>=0x80)
        bmp_printf(DASH_TXT(f,color) | FONT_TEXT_WIDTH(limit) | FONT_ALIGN_CENTER,
                   cx+1,cy-fontspec_height(f)/2,"%s",text);
}

static const char *panel_focus(const struct dash_data *d)
{
    if (!d->lens) return "--";
    if (!d->af) return "MF";
    switch (d->focus_mode)
    {
        case AF_MODE_ONE_SHOT: return "ONE SHOT";
        case AF_MODE_AI_SERVO: case 1: return "AI SERVO";
        case AF_MODE_AI_FOCUS: case 2: return "AI FOCUS";
        default: return "AF";
    }
}

static int panel_stock(const struct dash_data *d)
{
    for (int i=0; i<COUNT(panel_names); i++)
        if (streq(d->film,panel_names[i])) return i;
    return 10;
}

struct panel_paint { uint8_t bar,ink,strip[3]; };
static const struct panel_paint panel_colors[] = {
    {15,2,{12,19,15}}, {78,2,{1,15,12}}, {12,1,{12,15,19}}, {9,1,{9,19,15}},
    {11,1,{11,5,15}}, {6,1,{6,1,12}}, {6,1,{6,10,12}}, {1,2,{6,14,12}},
    {12,1,{60,12,1}}, {15,2,{67,1,15}}, {67,2,{48,61,74}}
};

/* Reel identity and lab activity are independent. The displayed film
 * always describes the next exposure, even during a mixed-stock queue. */
static void panel_film_title(const struct dash_data *d, int x, int y, int limit, int h, int color, int bg)
{
    int stock=panel_stock(d);
    if (stock==10) panel_label(x,y+h/2,limit,h>=22,color,d->film);
    else if (limit==140 && strlen(d->film)>12)
    {
        /* A's narrow right column stacks the brand above the emulsion. */
        char brand[12];
        int n=0;
        while (n<11 && d->film[n] && d->film[n]!=' ') { brand[n]=d->film[n]; ++n; }
        brand[n]=0;
        panel_type(x,422,limit,13,0,PN_LIGHT,bg,brand);
        panel_type(x,442,limit,17,0,color,bg,d->film+n+1);
    }
    else panel_type(x,y,limit,h,0,color,bg,d->film);
}

static void panel_stripe(int x,int y,int stock)
{
    for (int i=0;i<3;i++)
        for (int j=0;j<16;j++)
            panel_rect(x+17*i-j/3,y+j,16,1,panel_colors[stock].strip[i]);
}

static void panel_profile(const struct dash_data *d,int x,int y)
{
    int raw=d->output==2 && d->quality==PICQ_RAW_JPG_LARGE_FINE;
    int lut=d->output && (d->quality&0x10000);
    panel_stripe(x,y,panel_stock(d));
    panel_type(x+60,y,142,16,-1,COLOR_WHITE,-1,raw ? "LUT + CR2" : lut ? "LUT" : "BASE");
}

static void panel_status(const struct dash_data *d)
{
    int stock=panel_stock(d);
    int roll=d->theme==PANEL_ROLL,blue=d->theme==PANEL_RIDGE;
    int x=roll?419:105,w=roll?281:224,c=x+w/2;
    int ink=blue?PN_ICE:COLOR_YELLOW;
    if (!d->lab && !d->paused)
    {
        if (!d->compact && !roll && stock<10) panel_profile(d,x+7,18);
        return;
    }
    char text[32];
    int n=(unsigned)d->lab>>8,code=d->lab&255;
    if (code>=23 && code<30)
    {
        if (code==25) snprintf(text,sizeof(text),"LUT E%02d",n);
        else snprintf(text,sizeof(text),"%s",code==23?"LUT OK":code==24?"LUT STOP":
            code==27?"JPG OK":code==28?"RAW !":"LUT FULL");
        panel_label(c,26,w,0,code==23?ink:COLOR_ORANGE,text);
        return;
    }
    if (d->paused)
    {
        panel_label(c,26,w,0,ink,"Paused");
        return;
    }
    int cr=code>=30;
    int pc=COERCE(code-(cr?30:2),0,20)*5;
    char count[12]="",time[12]="";
    if (code==1) ++n;
    if (n>1) snprintf(count,sizeof(count)," +%d",n-1);
    if (d->eta>0) snprintf(time,sizeof(time)," ~%d%s",
        d->eta>=60?d->eta/60:d->eta,d->eta>=60?"m":"s");
    snprintf(text,sizeof(text),"%s %d%s%s%s",cr?"CR2":"LUT",pc,"%",count,time);
    panel_label(c,21,w,0,COLOR_WHITE,text);
    panel_rect(x,37,w,3,blue?64:PN_RULE);
    panel_rect(x,37,w*pc/100,3,ink);
}

static void panel_battery(int x, int y, int bars, int bg)
{
    int ink = bars<1 ? COLOR_RED : bars==1 ? COLOR_YELLOW : COLOR_WHITE;
    panel_pill(x,y,51,25,ink);
    panel_rect(x+3,y+3,45,19,bg);
    panel_rect(x+51,y+7,4,11,ink);
    int cells=bars<1 ? 0 : bars==1 ? 1 : 3;
    for (int i=0; i<cells; i++) panel_rect(x+6+14*i,y+6,11,13,ink);
}

static void panel_reel(int x, int y, int col, int bg, int stock)
{
    panel_pill(x,y+3,18,29,col);
    panel_rect(x+5,y,8,4,col);
    panel_rect(x+2,y+6,14,2,bg);
    panel_rect(x+2,y+27,14,2,bg);
    panel_rect(x+20,y+7,17,19,col);
    for(int i=0;i<3;i++)
    {
        panel_rect(x+22+5*i,y+9,3,3,bg);
        panel_rect(x+22+5*i,y+21,3,3,bg);
        if (stock<10) panel_rect(x+2,y+10+5*i,14,5,panel_colors[stock].strip[i]);
    }
}

/* Caller supplies the number of remaining Canon shots independently of
 * free bytes. A second RAW and JPEG in BACKUP consume additional space. */
static void panel_remaining(const struct dash_data *d,int roll,int blue,int bg)
{
    int low=d->space>=0 && d->space<128;
    if (d->compact && !low) return;
    char shots[12];
    int cx=roll?324:567;
    int ink=low?COLOR_ORANGE:COLOR_WHITE;
    if (d->shots<0 || d->shots>99999) snprintf(shots,sizeof(shots),"--");
    else snprintf(shots,sizeof(shots),"%d",d->shots);
    /* Outlined SD symbol differentiates shot count from free capacity. */
    int x=cx-47;
    panel_rect(x,7,17,18,ink);
    panel_rect(x+2,9,13,14,bg);
    for (int i=0;i<5;i++) panel_rect(x,7+i,5-i,1,bg);
    for (int i=0;i<3;i++) panel_rect(x+6+3*i,9,2,4,ink);
    panel_type(cx+10,6,76,19,0,ink,bg,shots);
    if (d->space<0) snprintf(shots,sizeof(shots),"--");
    else if (d->space<1024) snprintf(shots,sizeof(shots),"%d MiB",d->space);
    else snprintf(shots,sizeof(shots),"%d.%d GiB",d->space/1024,(d->space%1024)*10/1024);
    panel_type(cx,29,106,14,0,low?ink:blue?PN_ICE:PN_LIGHT,bg,shots);
}

static void panel_header(const struct dash_data *d)
{
    int roll = d->theme==PANEL_ROLL, blue = d->theme==PANEL_RIDGE;
    int bg = blue ? PN_SKY : COLOR_BLACK;
    int raw = d->quality & 0x60000, jpg = d->quality & 0x10000;
    const char *quality = raw ? (jpg ? "RAW+JPG" : "RAW") : jpg ? "JPG" : "--";
    panel_type(19,roll?11:7,roll?64:100,roll?30:36,-1,COLOR_WHITE,bg,get_shootmode_name_short(d->mode));
    if (roll)
    {
        panel_rect(12,52,696,1,PN_LIGHT);
        panel_status(d);
        if (d->compact)
        {
            if (d->battery<=1) panel_battery(195,13,d->battery,bg);
            panel_remaining(d,roll,blue,bg);
            return;
        }
        panel_rect(91,11,1,31,PN_RULE);
        panel_pill(102,12,81,28,COLOR_WHITE);
        panel_type(142,18,73,15,0,COLOR_BLACK,COLOR_WHITE,quality);
        panel_battery(195,13,d->battery,bg);
        panel_remaining(d,roll,blue,bg);
        panel_rect(397,11,1,31,PN_RULE);
        if (d->lab || d->paused) return;
        panel_type(456,17,100,17,0,COLOR_WHITE,bg,panel_focus(d));
        panel_rect(516,11,1,31,PN_RULE);
        char wb[16], mm[16];
        panel_label(567,26,91,0,COLOR_WHITE,dash_wb(d,wb,sizeof(wb)));
        panel_rect(617,11,1,31,PN_RULE);
        snprintf(mm,sizeof(mm),"%dmm",d->mm);
        panel_type(667,17,85,17,0,COLOR_WHITE,bg,d->mm ? mm : "--");
        return;
    }
    panel_rect(18,blue?49:53,684,blue?2:1,blue?PN_ICE:PN_RULE);
    panel_status(d);
    if (d->compact)
    {
        if (d->battery<=1) panel_battery(647,13,d->battery,bg);
        panel_remaining(d,roll,blue,bg);
        return;
    }
    if (blue)
    {
        panel_pill(388,10,104,29,COLOR_WHITE);
        panel_type(440,16,94,17,0,bg,COLOR_WHITE,quality);
    }
    else panel_type(487,14,135,22,1,COLOR_WHITE,bg,quality);
    panel_rect(507,11,2,31,blue?PN_ICE:PN_RULE);
    panel_remaining(d,roll,blue,bg);
    panel_rect(627,11,2,31,blue?PN_ICE:PN_RULE);
    panel_battery(647,13,d->battery,bg);
}

static void panel_footer(const struct dash_data *d)
{
    int blue = d->theme==PANEL_RIDGE;
    if (d->compact)
    {
        panel_rect(0,405,720,75,COLOR_BLACK);
        if (!blue) panel_rect(18,407,684,1,PN_RULE);
        panel_film_title(d,360,431,398,23,COLOR_WHITE,COLOR_BLACK);
        return;
    }
    char mm[16], wb[16];
    snprintf(mm,sizeof(mm),"%dmm",d->mm);
    const char *balance = dash_wb(d,wb,sizeof(wb));
    if (blue)
    {
        panel_rect(0,405,720,75,COLOR_BLACK);
        panel_reel(20,426,PN_ICE,COLOR_BLACK,panel_stock(d));
        panel_film_title(d,178,431,221,22,COLOR_WHITE,COLOR_BLACK);
        panel_rect(299,423,2,38,PN_ICE);
        panel_type(388,432,153,21,0,COLOR_WHITE,COLOR_BLACK,panel_focus(d));
        panel_rect(474,423,2,38,PN_ICE);
        panel_pill(487,425,95,34,PN_ICE);
        panel_label(534,442,87,0,PN_SKY,balance);
        panel_rect(594,423,2,38,PN_ICE);
        if (d->mm) panel_type(656,431,98,22,0,COLOR_WHITE,COLOR_BLACK,mm);
        else panel_label(655,442,95,0,PN_ICE,d->lens?"--":"No lens");
    }
    else
    {
        panel_rect(18,407,684,1,PN_RULE);
        if (d->lang && rbf_language_available())
        {
            panel_label(46,443,58,0,PN_LIGHT,"Focus");
            panel_type(131,434,102,17,0,COLOR_WHITE,COLOR_BLACK,panel_focus(d));
            panel_label(228,443,80,0,PN_LIGHT,"White Balance");
            panel_label(306,443,79,0,COLOR_WHITE,balance);
            panel_label(381,443,59,0,PN_LIGHT,"Focal length");
        }
        else
        {
            panel_type(93,433,151,20,0,COLOR_WHITE,COLOR_BLACK,panel_focus(d));
            panel_label(257,443,152,0,COLOR_WHITE,balance);
        }
        if (d->mm) panel_type(d->lang?454:416,434,d->lang?81:130,18,0,COLOR_WHITE,COLOR_BLACK,mm);
        else panel_label(d->lang?454:416,443,d->lang?81:130,0,COLOR_WHITE,d->lens?"--":"No lens");
        panel_rect(505,426,2,34,PN_RULE);
        panel_reel(520,426,COLOR_ORANGE,COLOR_BLACK,panel_stock(d));
        panel_film_title(d,635,433,140,19,COLOR_WHITE,COLOR_BLACK);
    }
}

static void panel_canister(const struct dash_data *d)
{
    int id=panel_stock(d);
    panel_blit(11+id,23,61);
    panel_film_title(d,135,310,243,25,COLOR_WHITE,COLOR_BLACK);
    if (id<10 && !d->compact) panel_profile(d,49,351);
    else for (int i=0; i<3; i++)
        for (int j=0; j<23; j++)
            panel_rect(49+70*i-j,346+j,63,1,panel_colors[id].strip[i]);
    panel_rect(269,65,1,307,PN_RULE);
    panel_rect(12,384,696,1,PN_LIGHT);
}

/* AE compensation is in eighth stops. Keep the real sign and show
 * overflow at either end; never present this as a live meter reading. */
static void panel_ev(const struct dash_data *d)
{
    int roll=d->theme==PANEL_ROLL, blue=d->theme==PANEL_RIDGE;
    int base=roll?452:379;
    int bg=blue?PN_SKY:COLOR_BLACK;
    int ink=blue?PN_ICE:COLOR_WHITE;
    int accent=roll?panel_colors[panel_stock(d)].bar:blue?COLOR_YELLOW:COLOR_ORANGE;
    panel_rect(0,base-53,720,73,bg);
    panel_rect(59,base,603,2,ink);
    for (int i=-9; i<=9; i++)
    {
        int x=360+i*100/3;
        int major=i%3==0;
        int h=major?18:8;
        panel_rect(x-1,base-h,major?3:2,h,major?ink:blue?110:PN_LIGHT);
        if (major)
        {
            char v[6];
            snprintf(v,sizeof(v),"%s%d",i>0?"+":"",i/3);
            panel_type(x,base-48,60,21,0,COLOR_WHITE,bg,v);
        }
    }
    int p=360+COERCE(d->ae,-24,24)*100/8;
    for (int j=0;j<16;j++) panel_rect(p-j*10/15,base+j,1+2*(j*10/15),1,accent);
    if (ABS(d->ae)>24)
    {
        for (int i=0;i<9;i++)
            panel_rect(d->ae>0?678+i:42-i,base-8+i,1,17-i*2,accent);
    }
}

static void panel_value(const struct dash_data *d, int field, char *s, int size)
{
    if (field==0)
    {
        if (d->tv==SHUTTER_BULB) snprintf(s,size,"BULB");
        else if (d->tv<15 || d->tv>FASTEST_SHUTTER_SPEED_RAW) snprintf(s,size,"--");
        else
        {
            const char *tv=lens_format_shutter(d->tv);
            if ((unsigned char)*tv==(unsigned char)SYM_1_SLASH[0]) snprintf(s,size,"1/%s",tv+1);
            else snprintf(s,size,"%s",tv);
        }
    }
    else if (field==1)
    {
        if (d->av<=0) snprintf(s,size,"--");
        else if (d->av>=100) snprintf(s,size,"F%d",d->av/10);
        else snprintf(s,size,"F%d.%d",d->av/10,d->av%10);
    }
    else if (d->iso>0) snprintf(s,size,"%d",d->iso);
    else snprintf(s,size,"AUTO");
}

#include "iris.inc"

struct panel_region { short x,y,w,h; };
#include "dirty.inc"

static void panel_paint_cell(const struct dash_data *d,int field)
{
    const struct panel_region *box=&panel_cells[d->theme-1][field];
    if (field>=PN_TITLE) { panel_partial(d,field,box); return; }
    if (field==3) { panel_ev(d); return; }
    char v[20];
    panel_value(d,field,v,sizeof(v));
    if (d->theme==PANEL_IRIS)
    {
        if (field==1)
        {
            panel_iris_blit(d->av,box->x,box->y);
            panel_type(204,165,135,52,0,COLOR_ORANGE,COLOR_BLACK,v);
        }
        else
        {
            panel_rect(box->x,box->y,box->w,box->h,COLOR_BLACK);
            panel_type(442,box->y+12,254,70,-1,COLOR_WHITE,COLOR_BLACK,v);
        }
    }
    else if (d->theme==PANEL_ROLL)
    {
        if (field==1)
        {
            const struct panel_paint *paint=&panel_colors[panel_stock(d)];
            panel_rect(box->x,box->y,box->w,box->h,COLOR_BLACK);
            panel_pill(box->x,box->y,box->w,box->h,paint->bar);
            panel_label(346,221,123,1,paint->ink,"Aperture");
            panel_type(695,180,273,82,1,paint->ink,paint->bar,v);
        }
        else
        {
            panel_rect(box->x,box->y,box->w,box->h,COLOR_BLACK);
            panel_type(695,box->y+8,272,84,1,COLOR_WHITE,COLOR_BLACK,v);
        }
    }
    else
    {
        panel_rect(box->x,box->y,box->w,box->h,PN_SKY);
        panel_type(120+240*field,112,216,77,0,COLOR_WHITE,PN_SKY,v);
    }
}

static void panel_render(const struct dash_data *d, unsigned bits, int full)
{
    if (full)
    {
        panel_rect(0,0,720,480,d->theme==PANEL_RIDGE?PN_SKY:COLOR_BLACK);
        panel_header(d);
        if (d->theme==PANEL_ROLL)
        {
            panel_canister(d);
            panel_label(346,112,123,1,COLOR_WHITE,"Shutter");
            panel_type(346,312,106,29,0,COLOR_WHITE,COLOR_BLACK,"ISO");
        }
        else
        {
            panel_footer(d);
            if (d->theme==PANEL_IRIS)
            {
                panel_label(388,135,82,1,PN_LIGHT,"Shutter");
                panel_type(388,226,73,25,0,PN_LIGHT,COLOR_BLACK,"ISO");
            }
            else
            {
                panel_label(120,83,202,1,PN_ICE,"Shutter");
                panel_label(360,83,202,1,PN_ICE,"Aperture");
                panel_type(600,71,150,24,0,PN_ICE,PN_SKY,"ISO");
                int field = d->mode==SHOOTMODE_TV ? 0 : d->mode==SHOOTMODE_AV ? 1 : -1;
                if (field>=0) panel_rect(44+field*240,200,152,4,COLOR_YELLOW);
                panel_blit(22,0,206);
            }
        }
    }
    /* Full render painted the rest above. Only walk the active bits. */
    if (full) bits=15;
    for (int i=0; bits; ++i,bits>>=1) if (bits&1) panel_paint_cell(d,i);
}

static int panel_intact(int theme)
{
    switch (theme)
    {
        case PANEL_IRIS: return bmp_getpixel(25,53)==PN_RULE && bmp_getpixel(25,407)==PN_RULE &&
                                bmp_getpixel(87,379)==COLOR_WHITE;
        case PANEL_ROLL: return bmp_getpixel(25,52)==PN_LIGHT && bmp_getpixel(25,384)==PN_LIGHT &&
                                bmp_getpixel(269,133)==PN_RULE;
        case PANEL_RIDGE: return bmp_getpixel(25,49)==PN_ICE && bmp_getpixel(21,405)==COLOR_BLACK &&
                                 bmp_getpixel(87,379)==PN_ICE;
        default: return bmp_getpixel(27,33)==DASH_ACCENT && bmp_getpixel(28,438)==DASH_ACCENT &&
                        bmp_getpixel(240,155)==DASH_RULE;
    }
}

static int panel_copy(int theme, unsigned changed)
{
    for (int i=0; changed; ++i,changed>>=1)
    {
        if (!(changed&1)) continue;
        const struct panel_region *p=&panel_cells[theme-1][i];
        if (!dash_copy(p->x,p->y,p->w,p->h)) return 0;
    }
    return 1;
}
