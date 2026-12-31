/* SPDX-License-Identifier: GPL-2.0-or-later
 * Reconstruct the eight blades from precomputed polar coordinates. The
 * amount of rotation varies with radius so the blades slide over each
 * other, rather than spinning the entire bezel. No trig, divisions, heap
 * or card reads on the camera. All writes stay within the 260px cell. */
static void __attribute__((noinline,noclone)) panel_iris_blit(int av, int x, int y)
{
    if (!panel_data || !panel_art[PANEL_IRIS] || x < 0 || y < 0 || x > 720-260 || y > 480-260) return;
    if (av <= 0) av = 28;   /* No lens: keep the S8 neutral position. */
    int index = 0;
    while (index+1 < COUNT(iris_states) &&
           av >= iris_states[index+1].minimum) ++index;
    const struct iris_state *state = &iris_states[index];
    const uint8_t *uv = panel_art[PANEL_IRIS]+ART_C;
    const uint8_t *shift = panel_art[PANEL_IRIS]+ART_C + (IRIS_PHASE-IRIS_POLAR) + 256*index;
    const uint8_t *curve = panel_art[PANEL_IRIS]+ART_C + (IRIS_CURVE-IRIS_POLAR);
    const uint8_t *palette = panel_art[PANEL_IRIS]+ART_C + (IRIS_TONES-IRIS_POLAR);
    /* The common S8 bezel includes the short initial segment of the arc. */
    panel_blit(0,x,y);
    uint8_t *dst = bmp_vram() + y*BMPPITCH + x;
    unsigned hole = state->hole;
    for (int j = 0; j < COUNT(iris_half); j++)
    {
        int half = iris_half[j];
        uint8_t *p = dst + (25+j)*BMPPITCH + 130-half;
        for (int i = 0; i < 2*half; i++, uv += 3)
        {
            unsigned r = uv[0];
            if (r < hole) { *p++ = COLOR_BLACK; continue; }
            /* Both dimensions in the curve lookup are bytes, even for
             * a bad record. The illumination row has five valid bits. */
            unsigned u = (uint8_t)(uv[1]-shift[r]);
            unsigned lum = curve[256*r+u];
            *p++ = palette[256*(uv[2]&31) + lum];
        }
    }
    const uint8_t *p = panel_art[PANEL_IRIS]+ART_C + (IRIS_ARC-IRIS_POLAR);
    for (int i = 0; i < state->arc; i++, p += 3)
        dst[p[1]*BMPPITCH + p[0]] = p[2];
}
