/* EOS 700D.115 photo quick controls. Included by dashboard.inc in shoot.c.
 * The UI works in option indices. Only the shoot task submits Canon requests.
 * The AF encoding varies by body and image quality uses a composite record:
 * both stay with the Canon UI and have no write mapping in this file. */
enum {
    POP_ISO, POP_WB, POP_AF, POP_QUALITY, POP_DRIVE, POP_EC,
    POP_STYLE, POP_AV, POP_TV, POP_COUNT
};

/* Freeze the persisted layout on entry, including when the popup returns
 * from a picker. Each three-bit group identifies a field, never a command.
 * Corrupt layouts fall back atomically without modifying preferences. */
extern int studio_q_order;
static unsigned pop_layout;
static unsigned pop_order(unsigned raw)
{
    unsigned seen=0;
    for (int i=0;i<6;i++)
    {
        unsigned id=(raw>>(3*i))&7;
        if (id>POP_STYLE || seen&(1u<<id)) return 0;
        seen|=1u<<id;
    }
    return raw>>18 ? 0 : raw;
}
static int pop_field(int pos)
{
    return pop_layout ? (int)((pop_layout>>(pos*3))&7) : pos;
}
extern int studio_pop_scalar(unsigned property);
extern int studio_film_applying(void);
extern volatile uint32_t studio_pop_wb_ph;

static int pop_photo_wb(void)
{
    return studio_pop_scalar(PROP_WB_MODE_PH) ? (int)studio_pop_wb_ph : (int)lens_info.wb_mode;
}

struct pop_option {
    int raw;
    const char *name;
};

static const struct pop_option pop_iso_opts[] = {
    {0,"Auto"}, {72,"100"}, {80,"200"}, {88,"400"}, {96,"800"},
    {104,"1600"}, {112,"3200"}, {120,"6400"}, {128,"12800"}
};
static const struct pop_option pop_wb_opts[] = {
    {WB_AUTO,"AWB"}, {WB_SUNNY,"Sunny"}, {WB_CLOUDY,"Cloudy"},
    {WB_SHADE,"Shade"}, {WB_TUNGSTEN,"Tungsten"}, {WB_FLUORESCENT,"Fluor."},
    {WB_FLASH,"Flash"}, {WB_CUSTOM,"Custom"}
};
static const struct pop_option pop_af_opts[] = {
    {AF_MODE_ONE_SHOT,"ONE SHOT"}, {AF_MODE_AI_FOCUS,"AI FOCUS"}, {AF_MODE_AI_SERVO,"AI SERVO"}
};
static const struct pop_option pop_quality_opts[] = {
    {0,"RAW"}, {1,"RAW+JPG"}, {2,"JPG"}
};
static const struct pop_option pop_drive_opts[] = {
    {DRIVE_SINGLE,"Single"}, {DRIVE_CONTINUOUS,"Burst"},
    {DRIVE_SELFTIMER_REMOTE,"10s"}, {DRIVE_SELFTIMER_2SEC,"2s"},
    {DRIVE_SELFTIMER_CONTINUOUS,"Timer+"}
};
static const struct pop_option pop_style_opts[] = {
    {0x81,"Standard"}, {0x82,"Portrait"}, {0x83,"Landscape"}, {0x86,"Mono"},
    {0x84,"Neutral"}, {0x85,"Faithful"}, {0x87,"Auto"},
    {0x21,"User1"}, {0x22,"User2"}, {0x23,"User3"}
};

/* Canon stores exposure in eighths of a stop. Include halves and thirds
 * here, then filter by C.Fn-1. An EF zoom may report a maximum aperture
 * between detents, so include intermediate endpoint labels as well. */
static const struct pop_option pop_ec_opts[] = {
    {-40,"-5.0"}, {-37,"-4.7"}, {-36,"-4.5"}, {-35,"-4.3"},
    {-32,"-4.0"}, {-29,"-3.7"}, {-28,"-3.5"}, {-27,"-3.3"},
    {-24,"-3.0"}, {-21,"-2.7"}, {-20,"-2.5"}, {-19,"-2.3"},
    {-16,"-2.0"}, {-13,"-1.7"}, {-12,"-1.5"}, {-11,"-1.3"},
    {-8,"-1.0"}, {-5,"-0.7"}, {-4,"-0.5"}, {-3,"-0.3"},
    {0,"0.0"}, {3,"+0.3"}, {4,"+0.5"}, {5,"+0.7"},
    {8,"+1.0"}, {11,"+1.3"}, {12,"+1.5"}, {13,"+1.7"},
    {16,"+2.0"}, {19,"+2.3"}, {20,"+2.5"}, {21,"+2.7"},
    {24,"+3.0"}, {27,"+3.3"}, {28,"+3.5"}, {29,"+3.7"},
    {32,"+4.0"}, {35,"+4.3"}, {36,"+4.5"}, {37,"+4.7"},
    {40,"+5.0"}
};
static const struct pop_option pop_tv_opts[] = {
    {16,"30s"}, {19,"25s"}, {20,"20s"}, {21,"20s"},
    {24,"15s"}, {27,"13s"}, {28,"10s"}, {29,"10s"},
    {32,"8s"}, {35,"6s"}, {36,"6s"}, {37,"5s"},
    {40,"4s"}, {43,"3.2s"}, {44,"3s"}, {45,"2.5s"},
    {48,"2s"}, {51,"1.6s"}, {52,"1.5s"}, {53,"1.3s"},
    {56,"1s"}, {59,"0.8s"}, {60,"0.7s"}, {61,"0.6s"},
    {64,"0.5s"}, {67,"0.4s"}, {68,"0.3s"}, {69,"0.3s"},
    {72,"1/4"}, {75,"1/5"}, {76,"1/6"}, {77,"1/6"},
    {80,"1/8"}, {83,"1/10"}, {84,"1/10"}, {85,"1/13"},
    {88,"1/15"}, {91,"1/20"}, {92,"1/20"}, {93,"1/25"},
    {96,"1/30"}, {99,"1/40"}, {100,"1/45"}, {101,"1/50"},
    {104,"1/60"}, {107,"1/80"}, {108,"1/90"}, {109,"1/100"},
    {112,"1/125"}, {115,"1/160"}, {116,"1/180"}, {117,"1/200"},
    {120,"1/250"}, {123,"1/320"}, {124,"1/350"}, {125,"1/400"},
    {128,"1/500"}, {131,"1/640"}, {132,"1/750"}, {133,"1/800"},
    {136,"1/1000"}, {139,"1/1250"}, {140,"1/1500"}, {141,"1/1600"},
    {144,"1/2000"}, {147,"1/2500"}, {148,"1/3000"}, {149,"1/3200"},
    {152,"1/4000"}
};
static const struct pop_option pop_av_opts[] = {
    {10,"F1.0"}, {11,"F1.1"}, {12,"F1.1"}, {13,"F1.2"}, {14,"F1.3"}, {15,"F1.3"},
    {16,"F1.4"}, {17,"F1.5"}, {18,"F1.6"}, {19,"F1.6"}, {20,"F1.7"}, {21,"F1.8"},
    {22,"F1.9"}, {23,"F2.0"}, {24,"F2.0"}, {25,"F2.1"}, {26,"F2.2"}, {27,"F2.2"},
    {28,"F2.4"}, {29,"F2.5"}, {30,"F2.7"}, {31,"F2.8"}, {32,"F2.8"}, {33,"F3.0"},
    {34,"F3.1"}, {35,"F3.2"}, {36,"F3.3"}, {37,"F3.5"}, {38,"F3.7"}, {39,"F3.8"},
    {40,"F4.0"}, {41,"F4.2"}, {42,"F4.4"}, {43,"F4.5"}, {44,"F4.5"}, {45,"F5.0"},
    {46,"F5.2"}, {47,"F5.4"}, {48,"F5.6"}, {49,"F5.9"}, {50,"F6.1"}, {51,"F6.3"},
    {52,"F6.7"}, {53,"F7.1"}, {54,"F7.3"}, {55,"F7.7"}, {56,"F8.0"}, {57,"F8.3"},
    {58,"F8.7"}, {59,"F9.0"}, {60,"F9.5"}, {61,"F10"}, {62,"F10.3"}, {63,"F10.8"},
    {64,"F11"}, {65,"F11.8"}, {66,"F12.3"}, {67,"F13"}, {68,"F13"}, {69,"F14"},
    {70,"F14.6"}, {71,"F15.3"}, {72,"F16"}, {73,"F16.7"}, {74,"F17.4"}, {75,"F18"},
    {76,"F19"}, {77,"F20"}, {78,"F20.7"}, {79,"F21.6"}, {80,"F22"}, {81,"F23.6"},
    {82,"F24.6"}, {83,"F25"}, {84,"F27"}, {85,"F29"}, {86,"F29.3"}, {87,"F30.6"},
    {88,"F32"}, {89,"F33.4"}, {90,"F34.8"}, {91,"F36"}, {92,"F38"}, {93,"F40"},
    {94,"F41.4"}, {95,"F43.3"}, {96,"F45"}
};

struct pop_table {
    const struct pop_option *options;
    int count;
    unsigned property;   /* 0 = display only, never submit a request */
};
#define POP_TABLE(opts, prop) { opts, COUNT(opts), prop }
static const struct pop_table pop_tables[POP_COUNT] = {
    [POP_ISO]     = POP_TABLE(pop_iso_opts, PROP_ISO),
    [POP_WB]      = POP_TABLE(pop_wb_opts, PROP_WB_MODE_PH),
    [POP_AF]      = POP_TABLE(pop_af_opts, 0),
    [POP_QUALITY] = POP_TABLE(pop_quality_opts, 0),
    [POP_DRIVE]   = POP_TABLE(pop_drive_opts, PROP_DRIVE),
    [POP_EC]      = POP_TABLE(pop_ec_opts, PROP_AE),
    [POP_STYLE]   = POP_TABLE(pop_style_opts, PROP_PICTURE_STYLE),
    [POP_AV]      = POP_TABLE(pop_av_opts, PROP_APERTURE),
    [POP_TV]      = POP_TABLE(pop_tv_opts, PROP_SHUTTER)
};
#undef POP_TABLE

static int pop_read_raw(int id)
{
    switch (id)
    {
        case POP_ISO: return lens_info.raw_iso;
        case POP_WB: return pop_photo_wb();
        case POP_AF:
            if (!lens_info.lens_exists || is_manual_focus()) return -1;
            if (af_mode == 1) return AF_MODE_AI_SERVO;
            if (af_mode == 2) return AF_MODE_AI_FOCUS;
            return af_mode;
        case POP_QUALITY:
        {
            int raw = pic_quality & 0x60000, jpg = pic_quality & 0x10000;
            return raw ? (jpg ? 1 : 0) : (jpg ? 2 : -1);
        }
        case POP_DRIVE: return drive_mode;
        case POP_EC: return lens_info.ae;
        case POP_STYLE: return lens_info.raw_picstyle;
        case POP_AV: return lens_info.lens_exists ? lens_info.raw_aperture : -1;
        case POP_TV: return lens_info.raw_shutter;
        default: return -1;
    }
}

/* A single walk defines both directions of the conversion. An absent
 * selection returns the count. No memory allocation or static text buffer. */
static int pop_find(int id, int wanted, const struct pop_option **option, int by_value)
{
    if (option) *option = NULL;
    if ((unsigned)id >= POP_COUNT) return 0;
    const struct pop_table *t = &pop_tables[id];
    int low = 0, high = 0;
    if (id == POP_AV)
    {
        low = lens_info.raw_aperture_min;
        high = lens_info.raw_aperture_max;
        if (!lens_info.lens_exists || !low || low > high) return 0;
    }
    int min_iso = id == POP_ISO ? MIN_ISO : 0;
    int ev = id == POP_EC || id == POP_TV || id == POP_AV;
    int half = ev && GetCFnData(0, 1) == 1;
    int count = 0;
    for (int i = 0; i < t->count; ++i)
    {
        int v = t->options[i].raw;
        if (id == POP_ISO && v && (v < min_iso || v > MAX_ISO)) continue;
        if (id == POP_TV && v > FASTEST_SHUTTER_SPEED_RAW) continue;
        if (id == POP_EC && ABS(v) > MAX_AE_EV * 8) continue;
        if (id == POP_AV && (v < low || v > high)) continue;
        if (ev && !(id == POP_AV && (v == low || v == high)))
        {
            int r = ABS(v) % 8;
            if (r != 0 && (half ? (r != 4) : (r != 3 && r != 5))) continue;
        }
        if (option && (by_value ? v : count) == wanted)
        {
            *option = &t->options[i];
            break;
        }
        ++count;
    }
    return count;
}

static int pop_count(int id)
{
    return pop_find(id, 0, NULL, 0);
}

static int pop_current(int id)
{
    const struct pop_option *opt;
    int index = pop_find(id, pop_read_raw(id), &opt, 1);
    return opt ? index : -1;
}

static int pop_raw_at(int id, int index)
{
    const struct pop_option *opt;
    pop_find(id, index, &opt, 0);
    return opt ? opt->raw : -999;
}

static const char *pop_name(int id, int index)
{
    const struct pop_option *opt;
    pop_find(id, index, &opt, 0);
    if (opt) return opt->name;
    if (id == POP_AF && lens_info.lens_exists && is_manual_focus()) return "MF";
    return "--";
}

static int pop_can_native(int id)
{
    if (id == POP_QUALITY) return 1;
    return id == POP_AF && lens_info.lens_exists && !is_manual_focus();
}

static int pop_can_set(int id)
{
    if ((unsigned)id >= POP_COUNT || !pop_tables[id].property) return 0;
    if ((id == POP_WB || id == POP_STYLE) && studio_film_applying()) return 0;
    if (!studio_pop_scalar(pop_tables[id].property)) return 0;
    if (lv || LV_PAUSED || is_movie_mode() || RECORDING || sensor_cleaning ||
        lens_info.job_state || dofpreview || studio_film_powering_off()) return 0;
    int mode = shooting_mode;
    if (mode != SHOOTMODE_M && mode != SHOOTMODE_AV &&
        mode != SHOOTMODE_TV && mode != SHOOTMODE_P) return 0;
    if (id == POP_EC) return mode != SHOOTMODE_M;
    if (id == POP_TV) return mode == SHOOTMODE_M || mode == SHOOTMODE_TV;
    if (id == POP_AV) return (mode == SHOOTMODE_M || mode == SHOOTMODE_AV) &&
        lens_info.lens_exists && lens_info.raw_aperture_min >= 10 &&
        lens_info.raw_aperture_max <= 96 &&
        lens_info.raw_aperture_min < lens_info.raw_aperture_max;
    return 1;
}

static int pop_write_context(void)
{
    return !get_halfshutter_pressed() && DISPLAY_IS_ON && gui_menu_shown() &&
           CURRENT_GUI_MODE == GUIMODE_ML_MENU && !studio_film_powering_off();
}

/* The same index may refer to a different aperture after zooming. Compare
 * both range endpoints and the actual lens report even when the selected
 * value itself remains available. The dial can then rebase on the new lens. */
struct pop_lens {
    uint32_t focal;
    uint16_t lens;
    uint8_t low, high;
};
static struct pop_lens pop_lens_read(void)
{
    return (struct pop_lens) {
        lens_info.focal_len, lens_info.lens_id,
        lens_info.raw_aperture_min, lens_info.raw_aperture_max
    };
}

static int pop_lens_same(struct pop_lens saved)
{
    struct pop_lens now = pop_lens_read();
    return now.focal == saved.focal && now.lens == saved.lens &&
           now.low == saved.low && now.high == saved.high;
}
