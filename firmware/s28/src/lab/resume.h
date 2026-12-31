/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef S12_COLOR_RESUME_H
#define S12_COLOR_RESUME_H
/* Caller keeps an 8-byte aligned work area and a separate 8-byte aligned
 * in-RAM copy of its leading context. After a successful resume, restore
 * the saved trailing bytes before calling film_row. Never restore pointers. */
unsigned film_context_bytes(void);
int film_resume(void *work,unsigned bytes,const void *bin,unsigned len,
                unsigned id,unsigned width,unsigned height,const void *saved_ctx);
#endif
