/* SPDX-License-Identifier: GPL-2.0-or-later
 * Bare-metal test symbols provided by ML and libgcc in the camera build.
 */
#include <stddef.h>
void *memset(void *dst, int n, size_t len)
{
    unsigned char *p = dst;
    while (len--) *p++ = n;
    return dst;
}
void *memcpy(void *dst, const void *src, size_t len)
{
    unsigned char *d = dst;
    const unsigned char *s = src;
    while (len--) *d++ = *s++;
    return dst;
}
int memcmp(const void *a, const void *b, size_t len)
{
    const unsigned char *d = a, *s = b;
    while (len--) {
        int n = *d++ - *s++;
        if (n) return n;
    }
    return 0;
}
char *strncpy(char *dst, const char *src, size_t len)
{
    char *d = dst;
    while (len && *src) { *d++ = *src++; len--; }
    while (len--) *d++ = 0;
    return dst;
}
int raise(int signal) { __builtin_trap(); }
