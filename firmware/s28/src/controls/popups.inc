/* Studio S10 for EOS 700D.115, GPL-2.0-or-later.
 * Physical keys only. Hand the front buffer to the ML menu host, so
 * the mode dial's exposure controls cannot also consume navigation.
 * GUI callbacks enqueue intent, the shoot task commits an explicit SET.
 * Never issue a property change from a painter or a key callback. */
#include "popup_paint.inc"
extern int studio_popup_host(void);
enum { POP_OFF, POP_GRID, POP_PICK, POP_DIRECT };
static volatile int pop_mode, pop_id, pop_index, pop_error, pop_closing;
static volatile unsigned pop_pending;
static volatile int pop_native;
static volatile unsigned pop_session, pop_revision;
#ifdef STUDIO_COMPACT
#include "studio_runtime.h"
static volatile unsigned pop_stamp,pop_stamp_rev;
#endif
static unsigned pop_held;
static uint32_t pop_started;
static int pop_shootmode;
static int pop_raw, pop_wanted;
static struct pop_lens pop_lens;

/* Single GUI producer, single shoot_task consumer. Only SET publishes an
 * immutable command. Wheel events and repaints never send properties. */
struct pop_request {
    unsigned session, serial;
    int id, index, before, target;
    struct pop_lens lens;
};
static volatile struct pop_request pop_command;
static volatile unsigned pop_watch, pop_seen;
extern void studio_film_notify(unsigned property);

/* Runs after the normal ML property handlers. Never assume a notification
 * is our reply. Only the shoot task can confirm the actual Canon value. */
void studio_pop_notify(unsigned property, unsigned len)
{
    if (len != 4) return;
    if (property == PROP_PICTURE_STYLE || property == PROP_WBS_BA || property == PROP_WBS_GM)
        studio_film_notify(property);
    unsigned serial = pop_pending;
    if (serial && property && property == pop_watch && !pop_closing)
    {
        pop_seen = serial;
        shoot_task_redraw();
    }
}

static void pop_cancel_pending(void)
{
    unsigned flags = cli();
    unsigned serial = pop_pending;
    int id = pop_command.id;
    pop_watch = pop_pending = 0;
    sei(flags);
    /* DONE carries the same field ID and a confirmed/not-confirmed bit. */
    if (serial) studio_rt_trace(ST_EV_PARAM_DONE, id, 0);
}

int studio_popup_cancelled(void) { return pop_closing; }
int studio_popup_active(void) { return pop_mode != POP_OFF; }

static int pop_safe(void)
{
    return !lv && !LV_PAUSED && !is_movie_mode() && !RECORDING &&
        DISPLAY_IS_ON && !EXT_MONITOR_CONNECTED && !sensor_cleaning &&
        !lens_info.job_state && !studio_film_powering_off() &&
        !get_halfshutter_pressed() && shooting_mode == pop_shootmode;
}

static void pop_repaint(void)
{
    ++pop_revision;
    menu_redraw();
}

void studio_popup_closed(void)
{
    pop_mode = POP_OFF;
#ifdef STUDIO_COMPACT
    pop_stamp=0;
#endif
    ++pop_session;
    pop_cancel_pending();
    pop_closing = 0;
}

void studio_popup_native(void)
{
    int key = pop_native;
    pop_native = 0;
    if (!key || !pop_safe() || !dash_ready() || !dash_visible || !studio_front_held()) return;
    dash_pause(500);
    dash_yield(0);
    fake_simple_button(key);
    if (key == BGMT_PRESS_RIGHT) fake_simple_button(BGMT_UNPRESS_RIGHT);
}

static void pop_close(int native)
{
    if (pop_closing || !pop_mode) return;
    pop_native = native;
    pop_closing = 1;
    pop_cancel_pending();
    if (gui_menu_shown()) gui_stop_menu();
}

static void pop_select(int id)
{
    pop_id = id;
    if (id == POP_AV) pop_lens = pop_lens_read();
    pop_raw = pop_read_raw(id);
    pop_index = pop_current(id);
    pop_wanted = pop_raw_at(id,pop_index);
    pop_error = 0;
}

static void pop_step(int delta)
{
    if (pop_mode == POP_GRID)
    {
        pop_select(pop_id);
        pop_mode = POP_PICK;
    }
    else if (pop_id == POP_AV && !pop_lens_same(pop_lens))
        pop_select(POP_AV);
    int count = pop_count(pop_id);
    if (count && pop_can_set(pop_id))
    {
        int i = pop_index;
        if (i < 0) i = delta > 0 ? -1 : count;
        i += delta;
        if (pop_id == POP_WB || pop_id == POP_STYLE || pop_id == POP_DRIVE)
            i = ((i % count) + count) % count;
        pop_index = COERCE(i,0,count-1);
        pop_raw = pop_read_raw(pop_id);
        pop_wanted = pop_raw_at(pop_id,pop_index);
        pop_error = 0;
    }
}

static void pop_submit(void)
{
    static unsigned next;
    if (!++next) ++next; /* zero means no command */
    struct pop_request r = {
        pop_session, next, pop_id, pop_index, pop_raw, pop_wanted, pop_lens
    };
    unsigned flags = cli();
    if (!pop_mode || pop_closing || pop_pending || r.session != pop_session)
    {
        sei(flags);
        return;
    }
    pop_command = r;
    pop_watch = pop_seen = 0;
    pop_pending = r.serial;
    sei(flags);
    /* REQ records field ID and the requested Canon scalar, never an index. */
    studio_rt_trace(ST_EV_PARAM_REQ, r.id, r.target);
    shoot_task_redraw();
}

static void pop_move(int dx, int dy)
{
    int id = pop_id, m = pop_shootmode;
    if (id >= POP_AV)
    {
        if (dy) id = pop_field(id == POP_TV ? 0 : 1);
        else if (m == SHOOTMODE_M) id = id == POP_TV ? POP_AV : POP_TV;
    }
    else
    {
        int p=0;
        while (p<5 && pop_field(p)!=id) ++p;
        if (dx) id=pop_field(3*(p/3)+(p%3+dx+3)%3);
        else if (dy<0 && p<3 && m!=SHOOTMODE_P)
            id=m==SHOOTMODE_TV || (m==SHOOTMODE_M && p==0) ? POP_TV : POP_AV;
        else id=pop_field((p+3)%6);
    }
    pop_select(id);
}

static int pop_down_bit(int k)
{
    return k == BGMT_PRESS_LEFT ? 1 : k == BGMT_PRESS_RIGHT ? 2 :
           k == BGMT_PRESS_UP ? 4 : k == BGMT_PRESS_DOWN ? 8 : k == BGMT_PRESS_SET ? 16 : 0;
}

int studio_pop_event(struct event *event)
{
    int k = event->param;
    if (IS_FAKE(event)) return 1;
    int release = k == BGMT_UNPRESS_LEFT ? 1 : k == BGMT_UNPRESS_RIGHT ? 2 :
           k == BGMT_UNPRESS_UP ? 4 : k == BGMT_UNPRESS_DOWN ? 8 : k == BGMT_UNPRESS_SET ? 16 : 0;
    if (release && (pop_held & release)) { pop_held &= ~release; return 0; }
    int bit = pop_down_bit(k);
    if (bit) pop_held &= ~bit;
    int direct = k == BGMT_PRESS_UP ? POP_WB : k == BGMT_PRESS_LEFT ? POP_DRIVE :
                 k == BGMT_PRESS_DOWN ? POP_STYLE : k == BGMT_PRESS_RIGHT ? POP_AF : -1;
    if (!pop_mode)
    {
        if (k != BGMT_Q && direct < 0) return 1;
        if (!dash_visible || !studio_front_held() || !dash_ready() || !panel_selected() ||
            studio_menu_handoff() || studio_notice_active() || get_halfshutter_pressed() ||
            (unsigned)shooting_mode > SHOOTMODE_M) return 1;
        pop_held |= bit;
        ++pop_session;
        pop_started = get_ms_clock();
        pop_shootmode = shooting_mode;
        pop_closing = pop_native = pop_pending = 0;
        pop_layout = pop_order(studio_q_order);
        pop_select(direct < 0 ? pop_field(0) : direct);
        pop_mode = direct < 0 ? POP_GRID : POP_DIRECT;
        gui_open_menu();
        return 0;
    }
    if (k == BGMT_PRESS_HALFSHUTTER)
    {
        pop_native = 0;
        pop_close(0);
        return 1;
    }
    int wheel = k == BGMT_WHEEL_LEFT || k == BGMT_WHEEL_UP ? -1 :
                k == BGMT_WHEEL_RIGHT || k == BGMT_WHEEL_DOWN ? 1 : 0;
    if (!wheel && !bit && k != BGMT_Q && k != BGMT_MENU && k != BGMT_TRASH &&
        k != BGMT_PLAY && k != BGMT_INFO && k != BGMT_LV &&
        k != BGMT_TOUCH_1_FINGER && k != BGMT_TOUCH_2_FINGER &&
        k != BGMT_UNTOUCH_1_FINGER && k != BGMT_UNTOUCH_2_FINGER &&
        k != BGMT_PRESS_ZOOM_IN && k != BGMT_PRESS_ZOOM_OUT) return 1;
    pop_held |= bit;
    if (pop_closing) return 0;
    /* Return the native action once, only after menu_close has reached
     * the idle shooting dialog. A pending SET is never written twice. */
    if (k == BGMT_PLAY || k == BGMT_LV)
    {
        pop_close(k);
        return 0;
    }
#ifdef STUDIO_COMPACT
    unsigned stamp=wheel?(unsigned)get_us_clock():0;
#endif
    if (pop_pending)
    {
        /* Stop waiting on exit. A sent Canon request cannot be recalled;
         * never issue a compensating write on a cancelled screen. */
        if (k == BGMT_Q || k == BGMT_TRASH || k == BGMT_MENU) pop_close(0);
        return 0;
    }
    if (k == BGMT_Q || k == BGMT_TRASH || (k == BGMT_MENU && pop_mode != POP_PICK))
    {
        pop_close(0);
        return 0;
    }
    if (k == BGMT_MENU) { pop_select(pop_id); pop_mode = POP_GRID; }
    else if (wheel) pop_step(wheel * COERCE((int)event->arg,1,16));
    else if (direct >= 0)
    {
        int x = k == BGMT_PRESS_LEFT ? -1 : k == BGMT_PRESS_RIGHT;
        int y = k == BGMT_PRESS_UP ? -1 : k == BGMT_PRESS_DOWN;
        if (pop_mode == POP_GRID) pop_move(x,y);
        else pop_step(x + y);
    }
    else if (k == BGMT_PRESS_SET)
    {
        if (pop_mode == POP_GRID) { pop_select(pop_id); pop_mode = POP_PICK; }
        else if (pop_can_native(pop_id))
        {
            pop_close(pop_id == POP_AF ? BGMT_PRESS_RIGHT : BGMT_Q);
            return 0;
        }
        else if (pop_can_set(pop_id) && pop_index >= 0 && !pop_error)
        {
            pop_submit();
        }
        else if (pop_mode == POP_DIRECT) { pop_close(0); return 0; }
        else { pop_select(pop_id); pop_mode = POP_GRID; }
    }
    else return 0;
#ifdef STUDIO_COMPACT
    pop_stamp=wheel?stamp:0;
    pop_stamp_rev=pop_revision+1;
#endif
    pop_repaint();
    return 0;
}

static int pop_owns_request(const struct pop_request *r)
{
    return pop_mode && !pop_closing && pop_pending == r->serial &&
           pop_session == r->session && pop_id == r->id && pop_index == r->index;
}

enum { POP_WAIT = -1, POP_REJECT = 0, POP_CONFIRMED = 1 };
/* One step of a shoot_task transaction. No waits, sleeps or retry writes.
 * The regular tick handles a missed queue wake and enforces the deadline.
 * A late reply may change the real camera; it cannot complete an old UI
 * session or trigger the WB companion write after cancellation. */
static int pop_advance(const struct pop_request *r)
{
    static unsigned sent, sent_at;
    int id = r->id;
    if (!pop_owns_request(r) || !pop_safe() || !studio_popup_host() ||
        !pop_write_context() || !pop_can_set(id) ||
        (id == POP_AV && !pop_lens_same(r->lens)) ||
        r->target == -999 || r->target != pop_raw_at(id,r->index))
        return POP_REJECT;
    int actual = pop_read_raw(id);
    if (sent != r->serial)
    {
        if (actual != r->before) return POP_REJECT;
        if (actual == r->target) return POP_CONFIRMED;
        sent_at = get_ms_clock();
        sent = r->serial;
        pop_watch = pop_tables[id].property;
        if (!pop_owns_request(r) || !pop_safe()) return POP_REJECT;
        prop_request_change(pop_tables[id].property, &r->target, sizeof(r->target));
        return POP_WAIT;
    }
    if ((unsigned)get_ms_clock() - sent_at >= 300u ||
        (actual != r->before && actual != r->target)) return POP_REJECT;
    if (pop_seen != r->serial || actual != r->target) return POP_WAIT;

    /* PH and Live View WB are distinct on this body. Do not touch gains,
     * Kelvin or shifts. Mirror only a confirmed, still-current PH request. */
    if (id == POP_WB && (int)lens_info.wb_mode != r->target &&
        studio_pop_scalar(PROP_WB_MODE_LV) && pop_owns_request(r) &&
        pop_write_context() && pop_safe() && studio_popup_host())
        prop_request_change(PROP_WB_MODE_LV, &r->target, sizeof(r->target));
    return POP_CONFIRMED;
}

static void pop_tick(void)
{
    if (!gui_menu_shown())
    {
        if (get_ms_clock()-pop_started > 1250U && !studio_menu_handoff()) studio_popup_closed();
        return;
    }
    if (pop_closing) return;
    if (!pop_safe()) { pop_close(0); return; }
    if (!studio_popup_host())
    {
        if (get_ms_clock()-pop_started > 1200U) pop_close(0);
        return;
    }
    if (!pop_pending) return;
    unsigned flags = cli();
    struct pop_request r = pop_command;
    sei(flags);
    int ok = pop_advance(&r);
    if (ok == POP_WAIT) return;
    /* A half-press or a menu close may have interrupted any camera call.
     * Publish a terminal result only to the same still-owned session. The
     * grid reads confirmed values itself. Do not re-query Canon in here. */
    flags = cli();
    if (!pop_owns_request(&r)) { sei(flags); return; }
    int leave = ok && pop_mode == POP_DIRECT;
    if (leave) { pop_closing = 1; pop_native = 0; }
    else if (ok) pop_mode = POP_GRID;
    else pop_error = 1;
    pop_watch = pop_pending = 0;
    ++pop_revision;
    sei(flags);
    studio_rt_trace(ST_EV_PARAM_DONE, r.id, ok);
    if (leave)
    {
        if (pop_session == r.session && gui_menu_shown()) gui_stop_menu();
    }
    else if (pop_session == r.session && !pop_closing) menu_redraw();
}

static void pop_frame(void)
{
    static unsigned rendered;
    static struct dash_data last;
    static int previous;
    if (!pop_mode || pop_closing || !pop_safe() || !studio_popup_host()) return;
    unsigned epoch=studio_rt_epoch, flips=studio_rt_flips;
    unsigned session = pop_session, rev = pop_revision;
    int grid = pop_mode == POP_GRID, id = pop_id;
    int idx = grid ? pop_current(id) : pop_index;
    int status = pop_pending ? 1 : pop_error ? 2 : pop_can_native(id) ? 3 :
        (!pop_can_set(id) || !pop_count(id)) ? 4 : 0;
    struct dash_data d = panel_read();
    uint8_t *src = dash_canvas ? dash_canvas : bmp_vram_idle();
    uint8_t *dst = dash_lcd();
    if (!d.theme || !src || !dst || src == dst) return;
    int lower = dash_canvas && rendered == session && !memcmp(&last,&d,sizeof(d)) &&
                previous != POP_AV && previous != POP_TV && id != POP_AV && id != POP_TV &&
                id != POP_ISO && id != POP_EC && previous != POP_ISO && previous != POP_EC;
    dash_committed = 0; /* popup now owns the shared dashboard canvas */
    studio_bmp_target(src);
    if (lower) pop_paint_lower(&d,grid,id,idx,status);
    else pop_paint(&d,grid,id,idx,status);
    studio_bmp_target(0);
    last = d;
    previous = id;
    rendered = session;
    if (!pop_mode || pop_closing || rev != pop_revision || session != pop_session ||
        !pop_safe() || !studio_popup_host()) return;
    if (!studio_rt_commit(ST_RT_POP,epoch,flips,dst))
    {
        if (pop_mode && !pop_closing && pop_safe() && studio_popup_host()) menu_redraw();
        return;
    }
    /* Compare rows to keep a stationary header stationary and repair a
     * late Canon flip without clearing a single visible pixel first. */
    for (int y=0; y<480; ++y)
    {
        if (!(y&15) && (dash_lcd() != dst || !pop_mode || pop_closing ||
            rev != pop_revision || session != pop_session ||
            !studio_popup_host() || !canon_gui_front_buffer_disabled() ||
            epoch!=studio_rt_epoch || flips!=studio_rt_flips))
        {
            ++studio_rt_drops;
            if (pop_mode && !pop_closing && pop_safe() && studio_popup_host()) menu_redraw();
            return;
        }
        int offset = y*BMPPITCH;
        if (memcmp(dst+offset,src+offset,720)) memcpy(dst+offset,src+offset,720);
    }
#ifdef STUDIO_COMPACT
    unsigned flags=cli(),stamp=0;
    if (rev==pop_revision && session==pop_session && pop_mode && !pop_closing &&
        rev==pop_stamp_rev && epoch==studio_rt_epoch && flips==studio_rt_flips)
    {
        stamp=pop_stamp;
        pop_stamp=0;
    }
    sei(flags);
    if (stamp) studio_latency_record(0,(unsigned)get_us_clock()-stamp);
#endif
}

void studio_popup_draw(void)
{
    if (!pop_closing && studio_popup_host())
    {
        if (!canon_gui_front_buffer_disabled()) canon_gui_disable_front_buffer(0);
        BMP_LOCK(pop_frame();)
    }
}
