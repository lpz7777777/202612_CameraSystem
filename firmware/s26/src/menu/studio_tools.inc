/* EOS 700D Studio. GPL-2.0. Included once from menu.c. */
CONFIG_INT("studio.dashboard", studio_dashboard, 1);
CONFIG_INT("studio.dash.theme", studio_dash_theme, 1);
static CONFIG_INT("studio.menu", studio_style, 1);
static CONFIG_INT("studio.home", studio_home, 1);

static MENU_UPDATE_FUNC(studio_theme_hint)
{
    if (!studio_dashboard)
        MENU_SET_WARNING(MENU_WARN_ADVICE, "Set Photo dashboard to Studio.");
}

/* ML links each entry into its own list. Both rows edit one persistent
 * setting, with the same choices, warnings and preview renderer. */
#define ST_THEME_ITEM { .name="Dashboard theme", .priv=&studio_dash_theme, \
    .max=3, .icon_type=IT_DICE, .update=studio_theme_hint,                 \
    .choices=(const char *[]){"Classic","Black Iris","Film Lab","Blue Ridge"}, \
    .help="Press SET, turn the dial, then SET to confirm." }

static struct menu_entry studio_preferences[] = {
    { .name="Film view", .priv=&studio_rolls, .max=1, .icon_type=IT_DICE,
      .choices=(const char *[]){"List","Rolls"}, .help="Use Q on Film to switch views in Studio." },
    { .name="LV film dial", .priv=&studio_film_lv_enabled, .max=1, .icon_type=IT_BOOL,
      .help="Photo LV at 1x. Hold SET and turn the dial." },
    { .name="LV film color", .priv=&studio_lv_color, .max=2, .icon_type=IT_DICE,
      .choices=(const char *[]){"Native only","On selection","Continuous LV+"},
      .help="Use LV+ when choosing film. Continuous color may slow Live View." },
    { .name="Menu design", .priv=&studio_style, .max=1, .icon_type=IT_DICE,
      .choices=(const char *[]){"Classic","Studio"}, .help="Change the layout without resetting your settings." },
    { .name="Photo dashboard", .priv=&studio_dashboard, .max=1, .icon_type=IT_DICE,
      .choices=(const char *[]){"Canon","Studio"}, .help="Choose the still photo standby screen." },
    ST_THEME_ITEM,
    { .name="Opening page", .priv=&studio_home, .max=1, .icon_type=IT_DICE,
      .choices=(const char *[]){"Last tab","Quick"}, .help="Choose where the trash button opens Magic Lantern." },
    { .name="Film JPEG development", .priv=&studio_lab_auto, .max=1, .icon_type=IT_BOOL,
      .help="Back up and develop newly captured JPEGs." },
    { .name="CR2 film preview", .priv=&studio_lab_raw, .max=1, .icon_type=IT_BOOL,
      .help="New RAW + L Fine pairs. Keep original CR2 in BACKUP. Uses extra space." },
    { .name="Development order", .priv=&studio_lab_burst,.max=1,.icon_type=IT_DICE,
      .choices=(const char*[]){"Paired","JPEG pair first"},
      .help="Prefer two JPEGs in a burst. The first CR2 preview may wait." },
    { .name="CR2 aligned reads", .priv=&studio_lab_align, .max=1, .icon_type=IT_BOOL,
      .help="Align CR2 source reads. Turn off for the S25 copy method." },
    { .name="I/O block limit", .priv=&studio_lab_io,.max=4,.icon_type=IT_DICE,
      .choices=(const char*[]){"Auto","8 KiB","16 KiB","32 KiB","64 KiB"},
      .help="Upper limit for the next transfer. Auto allows up to 64 KiB." },
};

/* Linked shortcuts only navigate. The theme selector edits in place. */
struct studio_link { char *menu; const char *target; };
static const struct studio_link studio_links[] = {
    {"Film", ""}, {"Shoot","Intervalometer"}, {"Shoot","Advanced Bracket"},
    {"Focus","Focus Stacking"}, {"Overlay","Zebras"}, {"Overlay","Focus Peak"},
    {"Prefs","Language"},{"Overlay","Cropmarks"}
};

static MENU_SELECT_FUNC(studio_jump)
{
    unsigned i = (unsigned)priv - 1;
    if (i < COUNT(studio_links))
    {
        const struct studio_link *link = &studio_links[i];
        select_menu_by_name(link->menu, link->target);
    }
}

static MENU_UPDATE_FUNC(studio_link_info)
{
    unsigned i = (unsigned)entry->priv - 1;
    if (i >= COUNT(studio_links)) return;
    MENU_SET_VALUE("%s", i == 0 ? studio_film_current() :
        i == 6 ? (studio_style ? "Studio" : "Classic") : studio_links[i].menu);
}

#define ST_LINK(i, title, hint) { .name=title, .priv=(void*)(i), .help=hint, \
    .select=studio_jump, .update=studio_link_info, .icon_type=IT_ACTION }
#include "personal.inc"
static struct menu_entry studio_shortcuts[] = {
    ST_LINK(1, "Film recipes", "Ten films. Press Q to switch between rolls and list."),
    ST_CENTER_ITEM,
    { .name="Profiles and stars", .select=menu_open_submenu,.children=scene_rows,
      .help="Recall three shooting setups or choose favorite film." },
    { .name="Personal layout", .select=menu_open_submenu,.children=layout_rows,
      .help="Change Q, Quick and Live View controls." },
    ST_LINK(5, "Zebras", "Mark highlights and shadows in LiveView."),
    ST_LINK(6, "Focus Peak", "Highlight sharp edges when focusing manually."),
    ST_THEME_ITEM,
    ST_LINK(7, "Preferences", "Language, menu design, photo dashboard and opening page."),
};
static const char *quick_name(unsigned id) {return studio_shortcuts[id].name;}
static void reorder_quick(void)
{
    /* Restore the logical order only with the menu closed. Do not overwrite
     * the original entry objects, their flags, or third-party menu links. */
    static unsigned last=0xfac688u;
    unsigned order=s24_order(quick_order,1);
    if (order==last || !menu_sem || take_semaphore(menu_sem,20)) return;
    struct menu *m=studio_shortcuts[0].parent_menu;
    struct menu_entry *scan=m?m->children:NULL;
    for (int i=0;i<8;i++)
    {
        if (scan!=&studio_shortcuts[s24_slot(last,1,i)]) goto done;
        scan=scan->next;
    }
    if (scan) goto done;
    for (int i=0;i<8;i++)
    {
        struct menu_entry *e=studio_shortcuts+s24_slot(order,1,i);
        e->prev=i?studio_shortcuts+s24_slot(order,1,i-1):NULL;
        e->next=i<7?studio_shortcuts+s24_slot(order,1,i+1):NULL;
        e->selected=(i==0);
        if (!i) m->children=e;
    }
    last=order;
done:
    give_semaphore(menu_sem);
}
#undef ST_LINK
#undef ST_THEME_ITEM

/* Integer-only calculations. No shutter, ISO, file or lens access. */
static const int st_den[] = {4000,3200,2500,2000,1600,1250,1000,800,640,500,400,320,
    250,200,160,125,100,80,60,50,40,30,25,20,15,13,10,8,6,5,4,3,2,1,-2,-4,-8,-15,-30};
static const int st_rates[] = {24,25,30,50,60};
static int st_base = 15, st_nd = 10, st_clip = 10, st_fps = 1, st_step = 5;

static MENU_UPDATE_FUNC(studio_base_value)
{
    int d = st_den[st_base];
    if (d > 1) MENU_SET_VALUE("1/%d s",d);
    else MENU_SET_VALUE("%d s",ABS(d));
}

static MENU_UPDATE_FUNC(studio_nd_value)
{
    MENU_SET_VALUE("%d EV",st_nd);
}

static void studio_duration(char *out, int size, int sec)
{
    if (sec >= 3600) snprintf(out,size,"%dh %02dm %02ds",sec/3600,sec/60%60,sec%60);
    else if (sec >= 60) snprintf(out,size,"%dm %02ds",sec/60,sec%60);
    else snprintf(out,size,"%d s",sec);
}

static MENU_UPDATE_FUNC(studio_nd_answer)
{
    int d = st_den[st_base], m = 1 << st_nd;
    if (d > m)
    {
        int ten = (10*d + m/2) / m;
        if (ten%10) MENU_SET_VALUE("1/%d.%d s",ten/10,ten%10);
        else MENU_SET_VALUE("1/%d s",ten/10);
    }
    else
    {
        int tenths = d < 0 ? 10*m*(-d) : (10*m + d/2)/d;
        if (tenths < 600 && tenths%10) MENU_SET_VALUE("%d.%d s",tenths/10,tenths%10);
        else studio_duration(info->value,MENU_MAX_VALUE_LEN,(tenths+5)/10);
        if (tenths > 300) MENU_SET_HELP("Over 30 seconds. Use Bulb with a tripod.");
    }
}

static MENU_UPDATE_FUNC(studio_seconds) { MENU_SET_VALUE("%d s",MENU_INT(entry)); }
static MENU_UPDATE_FUNC(studio_frames) { MENU_SET_VALUE("%d",st_clip * st_rates[st_fps]); }
static MENU_UPDATE_FUNC(studio_span)
{
    studio_duration(info->value,MENU_MAX_VALUE_LEN,(st_clip * st_rates[st_fps] - 1) * st_step);
}
static MENU_SELECT_FUNC(studio_readout) { /* calculated result, intentionally read-only */ }
static struct menu_entry studio_tools[] = {
    { .name="Base shutter", .priv=&st_base, .max=COUNT(st_den)-1, .update=studio_base_value,
      .help="Meter without the ND filter. Enter that shutter speed." },
    { .name="ND stops", .priv=&st_nd, .max=16, .update=studio_nd_value,
      .help="Light reduction in stops. ND64 is 6 stops, ND1000 about 10." },
    { .name="Target shutter", .select=studio_readout, .icon_type=IT_ACTION, .update=studio_nd_answer,
      .help="Same exposure with the filter. Camera settings stay unchanged." },
    { .name="Clip length", .priv=&st_clip, .min=1, .max=600, .update=studio_seconds,
      .help="How long the finished time-lapse should play." },
    { .name="Playback rate", .priv=&st_fps, .max=4, .icon_type=IT_DICE,
      .choices=(const char *[]){"24 fps","25 fps","30 fps","50 fps","60 fps"},
      .help="Choose a frame rate for the final video." },
    { .name="Shot spacing", .priv=&st_step, .min=1, .max=3600, .update=studio_seconds,
      .help="Allow enough time to expose and save each frame." },
    { .name="Frames needed", .select=studio_readout, .icon_type=IT_ACTION, .update=studio_frames,
      .help="Clip length multiplied by playback rate." },
    { .name="Time on site", .select=studio_readout, .icon_type=IT_ACTION, .update=studio_span,
      .help="First to last shutter start. Add time for the last exposure." },
};
