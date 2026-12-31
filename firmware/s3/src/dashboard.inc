/* EOS 700D 1.1.5, included by shoot.c. GPL-2.0-or-later.
 * Only claim the front buffer while the photo status dialog is current.
 * Physical keys, including the shutter and both dials, still go to Canon. */
extern int studio_dashboard;
extern const char *studio_film_current(void);
extern int studio_notice_active(void);
extern int ml_started;
extern int studio_front_take(void);
extern int studio_front_drop(void);
extern int studio_front_held(void);

static volatile int dash_visible;
static volatile int dash_refresh;
static volatile uint32_t dash_paused_at;
static volatile uint32_t dash_pause_ms;
static volatile int dash_dismiss_touch;
static volatile int dash_touch_contacts;

/* Half press is metering on this model. Exposure changes, AF and the dial
 * need the status screen until Canon actually opens a different dialog.
 * A shooting job, review, warning or another app always has precedence. */
static int dash_photo_context(void)
{
    return studio_dashboard && ml_started && !ml_shutdown_requested &&
           DISPLAY_IS_ON && !EXT_MONITOR_CONNECTED && !lv && !LV_PAUSED &&
           gui_state == GUISTATE_IDLE && !CURRENT_GUI_MODE && !is_movie_mode() &&
           !gui_menu_shown() && !sensor_cleaning && !lens_info.job_state &&
           !dofpreview && !icu_uilock && !RECORDING && display_idle();
}

static int dash_allowed(void)
{
    #ifdef CONFIG_CONSOLE
    extern int console_visible;
    if (console_visible) return 0;
    #endif
    uint32_t elapsed = (uint32_t)get_ms_clock() - dash_paused_at;
    if (elapsed < dash_pause_ms || (dash_touch_contacts && elapsed < 15000U))
        return 0;
    return dash_photo_context() && !studio_notice_active() && get_global_draw();
}

/* A single queued repaint is needed only if our page hid a native update.
 * Never redraw the outgoing dialog on a key press or on every idle tick. */
static void dash_yield(int restore)
{
    int owned = studio_front_drop();
    dash_visible = 0;
    if (owned && restore && DISPLAY_IS_ON && !ml_shutdown_requested &&
        !gui_menu_shown() && !lv && !LV_PAUSED && !sensor_cleaning &&
        !lens_info.job_state && !studio_notice_active())
        redraw();
}

static void dash_pause(unsigned ms)
{
    dash_paused_at = get_ms_clock();
    dash_pause_ms = ms;
}

/* Called immediately after a native GUI event. No bitmap lock, waits or
 * drawing here. In particular, a direction key can open the AF/WB picker. */
void studio_dashboard_check_dialog(void)
{
    if (dash_visible && !dash_photo_context())
        dash_yield(1);
}

void studio_dashboard_capture(void)
{
    /* Called on the property task. No GUI requests, waiting or painting. */
    if (dash_visible || studio_front_held())
    {
        studio_front_drop();
        dash_visible = 0;
    }
}

/* GUI shutdown commands bypass normal key handlers. */
void studio_dashboard_suspend(void)
{
    dash_pause(5000);
    dash_yield(0);
}

/* Do not let an ML redraw briefly expose Canon's status page between
 * two identical dashboard frames. Other apps keep their normal redraw. */
int studio_dashboard_owns_redraw(void)
{
    if (!dash_visible || !studio_front_held()) return 0;
    if (dash_allowed())
    {
        /* An expired notification may have covered part of our last frame.
         * Rebuild it in the shoot task, coalescing concurrent requests. */
        dash_refresh = 1;
        return 1;
    }
    dash_yield(0);
    return 0;
}

int studio_dashboard_event(int key)
{
    if (!studio_dashboard && !dash_dismiss_touch && !dash_visible) return 1;
    int down = key == BGMT_TOUCH_1_FINGER || key == BGMT_TOUCH_2_FINGER;
    int up = key == BGMT_UNTOUCH_1_FINGER || key == BGMT_UNTOUCH_2_FINGER;
    if (down || up)
    {
        if (dash_touch_contacts && (uint32_t)get_ms_clock() - dash_paused_at > 15000U)
        {
            dash_touch_contacts = 0;
            dash_dismiss_touch = 0;
        }
        int bit = (key == BGMT_TOUCH_1_FINGER || key == BGMT_UNTOUCH_1_FINGER) ? 1 : 2;
        if (down) dash_touch_contacts |= bit;
        else dash_touch_contacts &= ~bit;
        /* A notification may be drawn over the old page just after it
         * released the front buffer. Do not tap through that page. */
        if (down && (dash_visible || (studio_notice_active() && dash_photo_context())))
            dash_dismiss_touch = 1;
        dash_pause(6500);
        dash_yield(1);
        /* Do not apply this gesture to a hidden Canon touch target. */
        if (dash_dismiss_touch)
        {
            if (!dash_touch_contacts) dash_dismiss_touch = 0;
            return 0;
        }
        return 1;
    }

    if (key == BGMT_MENU || key == BGMT_PLAY || key == BGMT_TRASH ||
        key == BGMT_Q || key == BGMT_LV || key == BGMT_INFO ||
        key == BGMT_PRESS_ZOOM_IN || key == BGMT_PRESS_ZOOM_OUT)
    {
        /* These keys explicitly change screens. Let Canon or ML paint the
         * destination, with no intermediate return to the old status page. */
        dash_pause(320);
        dash_yield(0);
    }
    return 1;
}


struct dash_data
{
    int mode, tv, av, iso, ae, wb, kelvin, af, mm, battery, lens, shots, quality, lang;
    const char *film;
};

#define DASH_ACCENT COLOR_YELLOW
#define DASH_BG COLOR_GRAY(3)
#define DASH_RULE COLOR_GRAY(15)
#define DASH_DIM COLOR_GRAY(65)
#define DASH_TXT(font,fg) FONT(font,fg,NO_BG_ERASE)

static void dash_center(int font, int color, int x, int y, const char *s)
{
    bmp_printf(DASH_TXT(font,color) | FONT_ALIGN_CENTER, x, y, "%s", s);
}

/* Use the loaded ML sans face at double size, with a half-tone along
 * diagonals. Use only the bottom of the offscreen page as scratch space. */
static void dash_number(int cx, int y, const char *str, int limit)
{
    int f = FONT_LARGE;
    int w = bmp_string_width(f, str);
    if (w * 2 > limit)
    {
        f = FONT_MED_LARGE;
        w = bmp_string_width(f, str);
    }
    int h = fontspec_height(f);
    if (w <= 0 || w * 2 > limit || h > 36 || !h)
    {
        dash_center(FONT_MED, COLOR_WHITE, cx, y+20, str);
        return;
    }
    bmp_fill(COLOR_BLACK, 0, 439, w+4, h+2);
    bmp_printf(f, 2, 440, "%s", str);
    uint8_t *buf = bmp_vram();
    for (int j = 0; j < h; j++)
    {
        uint8_t *src = buf + (440+j)*BMPPITCH + 2;
        uint8_t *dst = buf + (y+32-h+2*j)*BMPPITCH + cx - w;
        for (int i = 0; i < w; i++, src++, dst+=2)
        {
            if (*src == COLOR_WHITE)
            {
                dst[0] = dst[1] = dst[BMPPITCH] = dst[BMPPITCH+1] = COLOR_WHITE;
                if (src[1] != COLOR_WHITE)
                    dst[2] = dst[BMPPITCH+2] = COLOR_GRAY(70);
            }
            else
            {
                int l = src[-1] == COLOR_WHITE, r = src[1] == COLOR_WHITE;
                int u = src[-BMPPITCH] == COLOR_WHITE, d = src[BMPPITCH] == COLOR_WHITE;
                if (l && u && !r && !d) dst[0] = COLOR_GRAY(50);
                if (r && u) dst[1] = COLOR_GRAY(50);
                if (l && d && !u && !r) dst[BMPPITCH] = COLOR_GRAY(50);
                if (r && d) dst[BMPPITCH+1] = COLOR_GRAY(50);
            }
        }
    }
}

static const char *dash_wb(const struct dash_data *d, char *kelvin, int size)
{
    switch (d->wb)
    {
        case WB_AUTO: return "AWB";
        case WB_SUNNY: return "Daylight";
        case WB_CLOUDY: return "Cloudy";
        case WB_SHADE: return "Shade";
        case WB_TUNGSTEN: return "Tungsten";
        case WB_FLUORESCENT: return "Fluorescent";
        case WB_FLASH: return "Flash";
        case WB_CUSTOM: return "Custom";
        case WB_KELVIN:
            snprintf(kelvin, size, "%d K", d->kelvin);
            return kelvin;
        default: return "--";
    }
}

static void dash_heading(int center, const char *text, int icon)
{
    int x = center - (bmp_string_width(FONT_MED, text)+32)/2;
    int y = 116;
    if (icon == 0) /* shutter timer */
    {
        draw_circle(x+11, y+11, 10, DASH_ACCENT);
        draw_circle(x+11, y+11, 9, DASH_ACCENT);
        bmp_fill(DASH_ACCENT, x+10, y+5, 2, 8);
        draw_line(x+11, y+11, x+16, y+14, DASH_ACCENT);
    }
    else if (icon == 1) /* iris blades */
    {
        static const int dx[] = { 11, 5, -5, -11, -5, 5 };
        static const int dy[] = { 0, 9, 9, 0, -9, -9 };
        draw_circle(x+11, y+11, 11, DASH_ACCENT);
        for (int k=0; k<6; ++k)
        {
            int p = (k+1)%6;
            draw_line(x+11+dx[k], y+11+dy[k], x+11+dx[p]/2, y+11+dy[p]/2, DASH_ACCENT);
        }
    }
    else
    {
        for (int k=0; k<4; ++k)
            bmp_fill(DASH_ACCENT, x+6*k, y+15-4*k, 4, 6+4*k);
    }
    bmp_printf(DASH_TXT(FONT_MED, DASH_DIM), x+32, y, "%s", text);
}

/* An exposure compensation scale, not a simulated light meter.
 * lens_info.ae is signed and expressed in eighths of a stop. */
static void dash_scale(int ae)
{
    bmp_printf(DASH_TXT(FONT_MED, DASH_DIM), 26, 267, "EV");
    for (int i=-18; i<=18; ++i)
    {
        int x = 360 + i*14;
        int h = i%6 == 0 ? 17 : i%2 == 0 ? 10 : 5;
        int col = !i ? DASH_ACCENT : h==17 ? COLOR_WHITE : h==10 ? DASH_DIM : COLOR_GRAY(35);
        bmp_fill(col, x-1, 294-h, 2, h);
        if (h==17)
        {
            char value[8];
            snprintf(value, sizeof(value), "%s%d", i>0 ? "+" : "", i/6);
            dash_center(FONT_MONO_20, col, x, 252, value);
        }
    }
    int p = 360 + COERCE(ae,-24,24)*84/8;
    for (int i=0; i<9; ++i)
        bmp_fill(DASH_ACCENT, p-i, 298+i, i*2+1, 1);
    int tenths = (ABS(ae)*10 + 4)/8;
    bmp_printf(DASH_TXT(FONT_MED, DASH_ACCENT) | FONT_ALIGN_RIGHT, 692, 267,
               "%s%d.%d", ae < 0 ? "-" : ae > 0 ? "+" : "", tenths/10, tenths%10);
}

static void dash_render(const struct dash_data *d)
{
    bmp_fill(COLOR_BLACK, 0, 0, 720, 480);
    bmp_fill(DASH_BG, 0, 91, 720, 139);
    bmp_fill(DASH_ACCENT, 26, 25, 4, 45);
    dash_number(71, 23, get_shootmode_name_short(d->mode), 80);
    bmp_printf(DASH_TXT(FONT_MED_LARGE,COLOR_WHITE), 123, 34, "EOS 700D");

    int raw = d->quality & 0x60000;
    int jpg = d->quality & 0x10000;
    bmp_printf(DASH_TXT(FONT_MED,COLOR_WHITE) | FONT_ALIGN_RIGHT, 469, 35,
               "%s", raw ? (jpg ? "RAW+JPG" : "RAW") : jpg ? "JPG" : "--");
    bmp_fill(DASH_RULE, 492, 32, 2, 28);
    /* Frames remaining on the selected card */
    bmp_draw_rect(DASH_DIM, 519, 40, 22, 16);
    draw_line(518, 36, 544, 36, DASH_DIM);
    draw_line(545, 36, 545, 54, DASH_DIM);
    if (d->shots < 0 || d->shots > 99999)
        bmp_printf(DASH_TXT(FONT_MED,COLOR_WHITE), 553, 35, "--");
    else
        bmp_printf(DASH_TXT(FONT_MED,COLOR_WHITE), 553, 35, "%d", d->shots);
    int bc = d->battery < 1 ? COLOR_RED : d->battery == 1 ? DASH_ACCENT : COLOR_WHITE;
    bmp_draw_rect(bc, 646, 36, 41, 20);
    bmp_draw_rect(bc, 647, 37, 39, 18);
    bmp_fill(bc, 689, 41, 4, 10);
    int cells = d->battery < 1 ? 0 : d->battery == 1 ? 1 : 3;
    for (int i=0; i<cells; ++i) bmp_fill(bc, 651+11*i, 41, 9, 11);

    for (int i=1; i<=2; ++i) bmp_fill(DASH_RULE, 240*i, 111, 1, 99);
    dash_heading(120, "Shutter", 0);
    dash_heading(360, "Aperture", 1);
    dash_heading(600, "ISO", 2);
    char value[20];
    if (d->tv == SHUTTER_BULB)
        dash_center(FONT_LARGE, COLOR_WHITE, 120, 162, "BULB");
    else if (d->tv < 15 || d->tv > FASTEST_SHUTTER_SPEED_RAW)
        dash_number(120, 150, "--", 214);
    else
    {
        const char *tv = lens_format_shutter(d->tv);
        if ((unsigned char)tv[0] == (unsigned char)SYM_1_SLASH[0])
            snprintf(value, sizeof(value), "1/%s", tv+1);
        else
            snprintf(value, sizeof(value), "%s", tv);
        dash_number(120, 150, value, 214);
    }
    if (d->av)
    {
        if (d->av >= 100) snprintf(value, sizeof(value), "F%d", d->av/10);
        else snprintf(value, sizeof(value), "F%d.%d", d->av/10, d->av%10);
        dash_number(360, 150, value, 210);
    }
    else dash_number(360, 150, "--", 210);
    if (d->iso)
    {
        snprintf(value, sizeof(value), "%d", d->iso);
        dash_number(600, 150, value, 210);
    }
    else dash_center(FONT_LARGE, COLOR_WHITE, 600, 162, "Auto");

    dash_scale(d->ae);
    bmp_fill(DASH_RULE, 26, 324, 668, 1);
    dash_center(FONT_MED, DASH_DIM, 120, 341, "White Balance");
    dash_center(FONT_MED, DASH_DIM, 360, 341, "Focus");
    dash_center(FONT_MED, DASH_DIM, 600, 341, "Focal length");
    dash_center(FONT_MED_LARGE, COLOR_WHITE, 120, 370, dash_wb(d,value,sizeof(value)));
    dash_center(FONT_MED_LARGE, COLOR_WHITE, 360, 370, d->af ? "AF" : "MF");
    if (d->mm) snprintf(value, sizeof(value), "%d mm", d->mm);
    dash_center(FONT_MED_LARGE, COLOR_WHITE, 600, 370, d->mm ? value : d->lens ? "--" : "No lens");

    /* Fill over the private scratch band before presenting the page. */
    bmp_fill(DASH_BG, 0, 418, 720, 62);
    bmp_fill(DASH_ACCENT, 27, 437, 33, 24);
    bmp_fill(DASH_BG, 30, 443, 27, 12);
    for (int i=0; i<5; ++i)
    {
        bmp_fill(DASH_BG, 30+6*i, 439, 3, 2);
        bmp_fill(DASH_BG, 30+6*i, 457, 3, 2);
    }
    bmp_printf(DASH_TXT(FONT_MED,DASH_DIM), 75, 438, "Film");
    /* Keep full 20-character English film names clear of the touch hint. */
    int size = bmp_string_width(FONT_MED_LARGE, d->film) <= 352 ? FONT_MED_LARGE :
               bmp_string_width(FONT_MED, d->film) <= 352 ? FONT_MED : FONT_MONO_20;
    bmp_printf(DASH_TXT(size,DASH_ACCENT) | FONT_TEXT_WIDTH(352), 134, 449-fontspec_height(size)/2, "%s", d->film);
    bmp_printf(DASH_TXT(FONT_MED,DASH_DIM) | FONT_ALIGN_RIGHT, 693, 438, "Tap for Canon");
}

/* Called by the existing shoot task, never by an input callback. Frame
 * comparisons keep idle metering cheap. A forced redraw or an exposure
 * change may repaint once; nothing is polled in a tight loop. */
static int dash_tick(void)
{
    static struct dash_data last;
    static uint32_t last_paint;
    if (!dash_allowed())
    {
        if (dash_visible || studio_front_held()) dash_yield(1);
        /* While yielding to the native Quick Control or shot screen, skip
         * legacy FlexInfo stamps. LV has its own independent overlays. */
        return studio_dashboard && !lv && !EXT_MONITOR_CONNECTED;
    }

    const char *film = studio_film_current();
    struct dash_data d = {
        shooting_mode, lens_info.raw_shutter, lens_info.lens_exists ? lens_info.aperture : 0,
        lens_info.raw_iso ? lens_info.iso : 0, lens_info.ae, lens_info.wb_mode,
        lens_info.kelvin, !is_manual_focus(), lens_info.lens_exists ? lens_info.focal_len : 0, battery_level_bars,
        lens_info.lens_exists, avail_shot, pic_quality, ml_language, film && *film ? film : "--"
    };
    uint32_t now = get_ms_clock();
    if (dash_visible && now - last_paint < 100U) return 1;
    BMP_LOCK(
        if (dash_allowed() && (!canon_gui_front_buffer_disabled() || studio_front_held()) &&
            (dash_refresh || !dash_visible || !studio_front_held() ||
            memcmp(&d, &last, sizeof(d)) || bmp_getpixel(27,33) != DASH_ACCENT ||
            bmp_getpixel(28,438) != DASH_ACCENT || bmp_getpixel(240,155) != DASH_RULE))
        {
            dash_refresh = 0;
            bmp_draw_to_idle(1);
            dash_render(&d);
            bmp_draw_to_idle(0);
            if (dash_allowed() && studio_front_take())
            {
                dash_visible = 1;
                if (dash_allowed() && studio_front_held())
                {
                    bmp_idle_copy(1,0);
                    last = d;
                    last_paint = now;
                }
                else dash_yield(1);
            }
        }
    )
    return 1;
}

#undef DASH_ACCENT
#undef DASH_BG
#undef DASH_RULE
#undef DASH_DIM
#undef DASH_TXT

