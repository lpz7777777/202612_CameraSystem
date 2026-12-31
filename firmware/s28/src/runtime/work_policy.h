/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef ST_WORK_POLICY_H
#define ST_WORK_POLICY_H
enum rt_reason { ST_READY, ST_SHUTTER, ST_DEVICE, ST_VIEWFINDER, ST_PLAYBACK, ST_DIALOG, ST_HALT, ST_REASON_COUNT };
/* A state transition normally signals us immediately. These are upper
 * bounds on waits if an optional GUI or property notification is missed. */
static inline unsigned rt_fallback_ms(unsigned why)
{
    if (why==ST_SHUTTER) return 60;
    if (why==ST_VIEWFINDER || why==ST_PLAYBACK) return 220;
    return 120;
}
#endif
