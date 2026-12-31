/* SPDX-License-Identifier: GPL-2.0-or-later
 * Fields 0..3 are S8's exposure rectangles. Every other cell also covers
 * the old ink, including translated text, descenders and empty bars. */
enum { PN_TITLE=4, PN_SHOTS, PN_BATT, PN_HEADER, PN_FOOTER, PN_STOCK, PN_N };
#define PN_BIT(n) (1u<<(n))

static const struct panel_region panel_cells[3][PN_N]={
    {{430,89,278,96},{74,61,260,260},{430,194,278,96},{0,326,720,73},
     {101,0,234,46},{510,2,114,46},{644,10,60,32},{0,0,720,54},{0,405,720,75}},
    {{414,63,295,100},{277,171,433,101},{414,277,295,100},{0,399,720,73},
     {410,0,300,46},{258,2,134,46},{192,10,60,32},{0,0,720,54},{0},{0,56,272,332}},
    {{8,106,224,89},{248,106,224,89},{488,106,224,89},{0,326,720,73},
     {101,0,234,46},{510,2,114,46},{644,10,60,32},{0,0,720,54},{0,405,720,75}}
};

static unsigned panel_dirty(const struct dash_data *d,const struct dash_data *last)
{
    unsigned bits=0;
    int roll=d->theme==PANEL_ROLL;
    if (d->shots!=last->shots || d->space!=last->space) bits|=PN_BIT(PN_SHOTS);
    if (d->battery!=last->battery) bits|=PN_BIT(PN_BATT);
    if (d->lab!=last->lab || d->paused!=last->paused || d->eta!=last->eta)
    {
        if (roll && !!(d->lab||d->paused)!=!!(last->lab||last->paused)) bits|=PN_BIT(PN_HEADER);
        else bits|=PN_BIT(PN_TITLE);
    }
    if (d->wb!=last->wb || d->kelvin!=last->kelvin || d->af!=last->af ||
        d->focus_mode!=last->focus_mode || d->mm!=last->mm || d->lens!=last->lens)
        bits|=roll ? PN_BIT(PN_HEADER) : PN_BIT(PN_FOOTER);
    if (d->quality!=last->quality || d->compact!=last->compact ||
        d->output!=last->output || d->film!=last->film)
    {
        bits|=PN_BIT(PN_HEADER);
        bits|=roll ? PN_BIT(PN_STOCK) : PN_BIT(PN_FOOTER);
    }
    /* The C stock stripe also determines aperture and EV accent. */
    if (roll && d->film!=last->film) bits|=2|8;
    if (bits&PN_BIT(PN_HEADER)) bits&=~(PN_BIT(PN_SHOTS)|PN_BIT(PN_BATT)|PN_BIT(PN_TITLE));
    return bits;
}

static void panel_partial(const struct dash_data *d,int field,const struct panel_region *box)
{
    int roll=d->theme==PANEL_ROLL, blue=d->theme==PANEL_RIDGE;
    int bg=blue && field<=PN_HEADER ? PN_SKY : COLOR_BLACK;
    panel_rect(box->x,box->y,box->w,box->h,bg);
    if (field==PN_HEADER) panel_header(d);
    else if (field==PN_FOOTER) panel_footer(d);
    else if (field==PN_STOCK) panel_canister(d);
    else if (field==PN_BATT)
    {
        if (!d->compact || d->battery<=1) panel_battery(roll?195:647,13,d->battery,bg);
    }
    else if (field==PN_SHOTS) panel_remaining(d,roll,blue,bg);
    else panel_status(d);
}
