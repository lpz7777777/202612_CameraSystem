/* SPDX-License-Identifier: GPL-2.0-or-later
 * Fused integer RGB888 -> 4:2:2 for complete 16x8 MCUs. Identical to
 * IJG v10's two-stage conversion: round each chroma sample before averaging.
 * The formulas subtract green to reduce the RGB matrix to four multiplies
 * per pixel and omit a lookup table. Each input pair produces 4 bytes.
 */
static __attribute__((noinline,optimize("O2"))) void s12_422(const unsigned char *rgb, unsigned char *y,
                    unsigned char *cb, unsigned char *cr, unsigned n)
{
    unsigned bias = 0;
    do {
        int g = rgb[1], r = rgb[0]-g, b = rgb[2]-g;
        int y0 = g + ((19595*r + 7471*b + 32768) >> 16);
        int u0 = (8421375 + 32768*b - 11058*r) >> 16;
        int v0 = (8421375 + 32768*r - 5329*b) >> 16;
        y[0] = y0;
        __asm__ volatile ("" : "+r"(u0), "+r"(v0) :: "memory");
        g = rgb[4]; r = rgb[3]-g; b = rgb[5]-g;
        int y1 = g + ((19595*r + 7471*b + 32768) >> 16);
        int u1 = (8421375 + 32768*b - 11058*r) >> 16;
        int v1 = (8421375 + 32768*r - 5329*b) >> 16;
        y[1] = y1;
        *cb++ = (u0 + u1 + bias) >> 1;
        *cr++ = (v0 + v1 + bias) >> 1;
        bias ^= 1;
        rgb += 6;
        y += 2;
    } while ((n -= 2) != 0);
}
