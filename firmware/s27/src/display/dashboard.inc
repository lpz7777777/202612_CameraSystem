/* EOS 700D 1.1.5, included by shoot.c. GPL-2.0-or-later.
 * Only own the front buffer in Canon's idle still-photo status dialog.
 * The existing shoot task paints. Input and property callbacks never wait. */
#include "studio_runtime.h"
extern int studio_dashboard;
extern const char *studio_film_current(void);
extern int studio_lab_badge(void);
extern int studio_minimal;
extern int studio_lab_eta(void);
extern int studio_lab_output_mode(void);
extern int studio_queue_paused(void);
extern int studio_notice_active(void);
extern int studio_film_powering_off(void);
extern int studio_menu_handoff(void);
extern int ml_started;
extern int studio_front_take(void);
extern int studio_front_adopt(void);
extern int studio_front_drop(void);
extern int studio_front_repair(void);
extern int studio_front_held(void);

static volatile int dash_visible;
static volatile int dash_refresh;
static volatile uint32_t dash_paused_at;
static volatile uint32_t dash_pause_ms;
static volatile uint32_t dash_touch_at;
static volatile int dash_touch;
static volatile int dash_swallow;
static volatile int dash_settling;
static uint32_t dash_stable_at;

#define DASH_TOUCH_MS 2500U
#define DASH_SETTLE_MS 100U

/* Half-press meters here. A genuine Q screen, warning, review, moving
 * mirror or another app always wins, even during the touch timeout. */
static int dash_photo_context(void)
{
    #ifdef CONFIG_CONSOLE
    extern int console_visible;
    if (console_visible) return 0;
    #endif
    return studio_rt_can(ST_RT_DASH) && !dofpreview && !icu_uilock &&
           display_idle() && get_global_draw();
}

static void dash_pause(unsigned ms)
{
    dash_paused_at = get_ms_clock();
    dash_pause_ms = ms;
}

static int dash_ready(void)
{
    if (!dash_photo_context()) return 0;
    uint32_t now = get_ms_clock();
    if (dash_touch && now - dash_touch_at < DASH_TOUCH_MS && !get_halfshutter_pressed())
        return 0;
    return now - dash_paused_at >= dash_pause_ms;
}

/* No redraw on a physical transition. Queue at most one repaint if a
 * native dialog's first frame may have been suppressed while we owned it. */
#include "surface.inc"

static void dash_yield(int restore)
{
    dash_dial_budget = 0;
    dash_committed = 0;
    int owned = studio_front_drop();
    dash_visible = 0;
    dash_settling = 0;
    if (owned && restore && DISPLAY_IS_ON && !studio_film_powering_off() &&
        !gui_menu_shown() && !studio_menu_handoff() && !lv && !LV_PAUSED &&
        !sensor_cleaning && !lens_info.job_state && !studio_notice_active())
        redraw();
}

void studio_dashboard_changed(void);

/* Losing the hardware flag inside the same status dialog does not mean
 * the dialog changed. An actual transfer to ML has already cleared our
 * ownership token, and must never be reversed here. */
static void dash_check_front(void)
{
    if (!dash_visible || studio_front_held()) return;
    if (!studio_menu_handoff() && dash_ready() && studio_front_repair())
    {
        dash_refresh = 1;
        studio_dashboard_changed();
    }
    else dash_visible = 0;
}

/* Canon has handled an event. Never wait for the drawing task here. */
void studio_dashboard_check_dialog(void)
{
    dash_check_front();
    if (dash_visible && !dash_photo_context()) dash_yield(1);
}

void studio_dashboard_capture(void)
{
    /* Property task, including when shoot_task is busy taking a picture. */
    if (dash_visible || studio_front_held()) dash_yield(0);
}

void studio_dashboard_suspend(void)
{
    dash_pause(5000);
    dash_yield(0);
}

/* Reuse the one-slot shoot queue and cap early wakeups during dial bursts.
 * The regular 50 ms tick still catches the last value of every burst. */
void studio_dashboard_changed(void)
{
    static uint32_t last_post;
    if (!dash_visible || !studio_front_held() || gui_menu_shown() || lv) return;
    uint32_t now = get_ms_clock();
    if (now - last_post < 25U) return;
    last_post = now;
    shoot_task_redraw();
}

int studio_dashboard_owns_redraw(void)
{
    /* _redraw_do would briefly lift the menu's front-buffer protection. */
    if (studio_menu_handoff()) return 1;
    dash_check_front();
    if (!dash_visible || !studio_front_held()) return 0;
    if (dash_ready())
    {
        /* ML notifications draw directly over our page. Keep Canon out
         * until they expire, then clean up the pixels they covered. */
        dash_refresh = 1;
        return 1;
    }
    dash_yield(0);
    return 0;
}

int studio_dashboard_event(int key)
{
    if (!studio_dashboard && !dash_visible && !dash_swallow) return 1;
    if (dash_visible && (key == BGMT_WHEEL_LEFT || key == BGMT_WHEEL_RIGHT ||
                         key == BGMT_WHEEL_UP || key == BGMT_WHEEL_DOWN))
    {
        dash_dial_time = get_ms_clock();
        dash_dial_budget = 2;
        dash_dial_seq++;
    }
    else if (key != GMT_OLC_INFO_CHANGED) dash_dial_budget = 0;
    int down = key == BGMT_TOUCH_1_FINGER || key == BGMT_TOUCH_2_FINGER;
    int up = key == BGMT_UNTOUCH_1_FINGER || key == BGMT_UNTOUCH_2_FINGER;
    if (down || up)
    {
        uint32_t now = get_ms_clock();
        /* A stale UNTOUCH or a missing second-finger release must not keep
         * the camera in Canon mode. Track one gesture, not a contact mask. */
        if (up && dash_swallow)
        {
            if (key == BGMT_UNTOUCH_1_FINGER) dash_swallow = 0;
            return 0;
        }
        if (gui_menu_shown() || lv || !dash_photo_context()) return 1;
        if (down && dash_visible && studio_front_held())
        {
            /* The first tap reveals Canon, never its hidden touch target. */
            dash_swallow = 1;
            dash_touch_at = now;
            dash_touch = 1;
            dash_yield(1);
            return 0;
        }
        if (down && dash_swallow && dash_touch && now - dash_touch_at < DASH_TOUCH_MS)
            return 0;
        dash_swallow = 0;
        dash_touch_at = now;
        dash_touch = 1;
        return 1;
    }

    if (key == BGMT_PRESS_HALFSHUTTER || key == BGMT_TRASH)
    {
        dash_touch = 0;
        /* Trash opens ML. Its menu task takes ownership without briefly
         * enabling Canon between the two pages. */
        return 1;
    }
    if (key == BGMT_MENU || key == BGMT_PLAY || key == BGMT_Q ||
        key == BGMT_LV || key == BGMT_INFO ||
        key == BGMT_PRESS_ZOOM_IN || key == BGMT_PRESS_ZOOM_OUT)
    {
        if (dash_visible || dash_touch || dash_photo_context())
        {
            dash_touch = 0;
            dash_pause(320);
            dash_yield(0);
        }
    }
    return 1;
}

struct dash_data
{
    int mode, tv, av, iso, ae, wb, kelvin, af, mm, battery, lens, shots, quality, lang;
    const char *film;
    int theme, focus_mode, lab;
    int compact, space, eta, output, paused;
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
    /* Canon represents thirds of a stop as 3/8 and 5/8. */
    int tenths = ABS(ae)/8*10 + ("01235789"[ABS(ae)&7]-'0');
    bmp_printf(DASH_TXT(FONT_MED, DASH_ACCENT) | FONT_ALIGN_RIGHT, 692, 267,
               "%s%d.%d", ae < 0 ? "-" : ae > 0 ? "+" : "", tenths/10, tenths%10);
}

static void dash_exposure(const struct dash_data *d, unsigned changed)
{
    char value[20];
    if (changed & 1)
    {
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
    }
    if (changed & 2)
    {
        if (d->av)
        {
            if (d->av >= 100) snprintf(value, sizeof(value), "F%d", d->av/10);
            else snprintf(value, sizeof(value), "F%d.%d", d->av/10, d->av%10);
            dash_number(360, 150, value, 210);
        }
        else dash_number(360, 150, "--", 210);
    }
    if (changed & 4)
    {
        if (d->iso)
        {
            snprintf(value, sizeof(value), "%d", d->iso);
            dash_number(600, 150, value, 210);
        }
        else dash_center(FONT_LARGE, COLOR_WHITE, 600, 162, "Auto");
    }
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
    dash_exposure(d, 7);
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

/* Called only under BMP_LOCK. On handoff Canon may have cleared the
 * menu hold already. Transfer or reclaim it only for a usable page. */
#include "panel.inc"
#include "popup_params.inc"

static struct dash_data panel_read(void)
{
    const char *film = studio_film_current();
    /* Only cached Canon properties here. No FAT call under BMP_LOCK.
     * 700D.115 reports battery bars, not charge in percent. */
    const struct card_info *card=get_shooting_card();
    int space=card && card->cluster_size>0 && card->free_space_raw>=0
        ? get_free_space_32k(card)/32 : -1;
    int lab=studio_lab_badge();
    int eta=lab ? studio_lab_eta() : 0;
    struct dash_data d = {
        shooting_mode, lens_info.raw_shutter, lens_info.lens_exists ? lens_info.aperture : 0,
        lens_info.raw_iso ? lens_info.iso : 0, lens_info.ae, pop_photo_wb(),
        lens_info.kelvin, !is_manual_focus(), lens_info.lens_exists ? lens_info.focal_len : 0, battery_level_bars,
        lens_info.lens_exists, avail_shot, pic_quality, ml_language, film && *film ? film : "--",
        panel_selected(), af_mode, lab,
        !!studio_minimal, space, eta>60 ? ((eta+59)/60)*60 : eta,
        studio_lab_output_mode(), studio_queue_paused()
    };
    return d;
}

#include "panel_preview.inc"
#include "popups.inc"

static int dash_present(int handoff)
{
    static struct dash_data last;
    if (!dash_ready() || studio_notice_active()) return 0;
    if (!handoff && (studio_menu_handoff() ||
        (canon_gui_front_buffer_disabled() && !studio_front_held()))) return 0;

    dash_paint_epoch = studio_rt_epoch;
    dash_paint_flips = studio_rt_flips;
    dash_paint_id = dash_flips;
    dash_output = dash_lcd();
    if (!dash_output) return 0;
    unsigned seq=dash_dial_seq, dial=dash_dial_time;
    struct dash_data d = panel_read();
    /* Keep "compose every field" and "publish every pixel" independent.
     * A swapped or damaged LCD does not invalidate a committed private
     * backing image. A previous aborted render, handoff or borrowed canvas
     * always does. Never adopt pixels from either of Canon's two pages. */
    int full = handoff || !dash_visible || !studio_front_held() || !dash_committed;
    unsigned changed = (d.tv != last.tv) | ((d.av != last.av) << 1) |
                       ((d.iso != last.iso) << 2) | ((d.ae != last.ae) << 3);
    if (!full)
    {
        if (d.theme)
        {
            full=d.theme!=last.theme || d.lang!=last.lang || d.mode!=last.mode;
            if (!full) changed|=panel_dirty(&d,&last);
        }
        else
        {
            struct dash_data fixed = d;
            fixed.tv = last.tv;
            fixed.av = last.av;
            fixed.iso = last.iso;
            fixed.ae = last.ae;
            full = memcmp(&fixed, &last, sizeof(last)) != 0;
        }
        /* Classic numerals use the footer as a scratchpad. */
        if (!d.theme && changed && dash_canvas) full = 1;
    }

    static unsigned measured;
    unsigned start = get_ms_clock();
    struct dash_damage repair = {0};
    /* Consume only the request already observed. An interrupt during
     * sentinel reads, scanning or painting can request the next frame. */
    unsigned flags = cli();
    int requested = dash_refresh;
    dash_refresh = 0;
    sei(flags);
    int transfer = full || requested || dash_output != dash_shown ||
                   dash_paint_id != dash_shown_id || !panel_intact(d.theme);
    if (!transfer) transfer = dash_find_damage(&repair);
    if (transfer && !dash_canvas) full = 1;
    if (!transfer && !changed && !repair.w) return 1;
    dash_pixels=0;
    dash_committed = 0;
    dash_source = dash_canvas ? dash_canvas : bmp_vram_idle();
    if (!dash_source || dash_source == dash_output || !dash_frame_valid())
        { dash_refresh=1; return 0; }
    if (full || changed)
    {
        studio_bmp_target(dash_source);
        if (d.theme) panel_render(&d, changed, full);
        else if (full) dash_render(&d);
        else
        {
            for (int col=0; col<3; col++)
                if (changed & (1u << col)) bmp_fill(DASH_BG, 4+240*col, 146, 232, 72);
            dash_exposure(&d, changed);
            if (changed & 8)
            {
                bmp_fill(COLOR_BLACK, 0, 244, 720, 72);
                dash_scale(d.ae);
            }
        }
        studio_bmp_target(0);
    }

    /* GUI and exposure callbacks may have preempted the renderer. */
    if (!dash_ready() || studio_notice_active() ||
        (!handoff && studio_menu_handoff()) || (!full && !studio_front_held()))
    {
        dash_refresh = 1;
        return 0;
    }
    if (!dash_frame_valid() ||
        !(handoff ? studio_front_adopt() : studio_front_take()))
    {
        dash_refresh = 1;
        return 0;
    }
    dash_visible = 1;
    int ok = dash_ready() && studio_front_held() &&
             studio_rt_commit(ST_RT_DASH,dash_paint_epoch,dash_paint_flips,dash_output);
    if (ok && transfer) ok = dash_copy(0, 0, 720, 480);
    else if (ok && d.theme) ok = panel_copy(d.theme, changed);
    else if (ok)
    {
        for (int col=0; col<3 && ok; col++)
            if (changed & (1u << col)) ok = dash_copy(4+240*col, 146, 232, 72);
        if (ok && (changed & 8)) ok = dash_copy(0, 244, 720, 72);
    }
    if (ok && repair.w) ok = dash_copy(repair.x,repair.y,repair.w,repair.h);
    if (!ok || !dash_same_page() || !dash_ready() || studio_notice_active())
    {
        dash_refresh = 1;
        /* A flip inside the same shooting dialog is a lost copy, not
         * an exit. Do not show Canon for the entire settle delay. */
        if (!handoff && dash_visible && dash_ready() &&
            !studio_menu_handoff() && (studio_front_held() || studio_front_repair()))
        {
            studio_dashboard_changed();
            return 0;
        }
        dash_yield(!handoff);
        return 0;
    }
    dash_settling = 2; /* confirmed stable, including menu resume */
    dash_shown = dash_output;
    dash_shown_id = dash_paint_id;
    last = d;
    dash_committed = 1;
    unsigned stop=get_ms_clock();
    studio_paint_ms=stop-start;
    studio_paint_px=dash_pixels;
    if (transfer) ++studio_paint_full;
    else ++studio_paint_part;
    if (repair.w) ++studio_paint_repairs;
    if (!full && (transfer || !changed)) ++studio_paint_reuses;
    if ((changed & 15) && seq!=measured && seq==dash_dial_seq)
    {
        measured=seq;
        if (stop-dial<1000U) studio_dial_ms=stop-dial;
    }
    return 1;
}

/* Called synchronously by menu_task after returning to the photo dialog.
 * On failure menu_close restores Canon and issues its usual redraw. */
int studio_dashboard_resume(void)
{
    if (!studio_menu_handoff() || !dash_ready() || studio_notice_active()) return 0;
    int ok = 0;
    BMP_LOCK(
        ok = dash_present(1);
    )
    return ok;
}

/* Reuse shoot_task's existing wait and one-slot message queue. There is
 * no extra stack, task or timer. Verify a different set of rows on
 * each tick so even isolated screen damage will be noticed. */
static int dash_tick(void)
{
    if (studio_popup_active()) { dash_committed = 0; pop_tick(); return 1; }
    uint32_t now = get_ms_clock();
    if (dash_touch && (now - dash_touch_at >= DASH_TOUCH_MS || get_halfshutter_pressed()))
        dash_touch = 0;
    dash_check_front();
    if (studio_menu_handoff()) return 1;
    if (!dash_ready())
    {
        dash_settling = 0;
        if (dash_visible || studio_front_held()) dash_yield(1);
        /* Keep FlexInfo out of the temporary Canon-only page. */
        return studio_dashboard && !lv && !EXT_MONITOR_CONNECTED;
    }
    if (studio_notice_active())
    {
        dash_refresh = 1;
        return 1;
    }
    if (!dash_visible && dash_settling != 2)
    {
        /* Require a short, continuous idle interval after a native
         * transition. Never bounce back between rapid dialog changes. */
        if (!dash_settling)
        {
            dash_stable_at = now;
            dash_settling = 1;
        }
        if (now - dash_stable_at < DASH_SETTLE_MS) return 1;
    }
    dash_prepare();
    BMP_LOCK(
        dash_present(0);
    )
    return 1;
}

#undef DASH_TOUCH_MS
#undef DASH_SETTLE_MS
#undef DASH_ACCENT
#undef DASH_BG
#undef DASH_RULE
#undef DASH_DIM
#undef DASH_TXT
