/* SPDX-License-Identifier: GPL-2.0-or-later
 * RGB888 -> signed UYVY. Width must be a multiple of four pixels.
 * Match IJG 10's round-each-pixel, then average with 0,1,0,1... bias.
 * Subtracting 128*65536 from each Q16 chroma base before the ASR keeps
 * the final byte centered, even when the signed pair sum is negative.
 */
.syntax unified
.arm
.text
.align 2
.global s38_pack
.type s38_pack,%function
s38_pack:
    cmp     r2,#0
    bxeq    lr
    tst     r2,#3
    bxne    lr
    push    {r4-r11,lr}
    add     r2,r1,r2,lsl #1
    ldr     r4,=19595 | (7471<<16)
    ldr     r5,=(65536-11058) | ((65536-5329)<<16)
    ldr     r6,=32767
.macro one off cb cr
    ldrb    r9,[r0,#1]
    ldrb    r8,[r0],#3
    ldrb    r10,[r0,#-1]
    sub     r8,r8,r9
    sub     r10,r10,r9
    smulbb  lr,r8,r4
    smlabb  \cb,r8,r5,r6
    smlabt  lr,r10,r4,lr
    smlabt  \cr,r10,r5,r6
    add     lr,lr,#32768
    add     \cb,\cb,r10,lsl #15
    add     r9,r9,lr,asr #16
    add     \cr,\cr,r8,lsl #15
    strb    r9,[r1,#\off]
.endm
.macro two odd
    one 1,r11,ip
    mov     r11,r11,asr #16
    mov     ip,ip,asr #16
    one 3,r3,r7
.if \odd
    add     r11,r11,#1
    add     ip,ip,#1
.endif
    add     r11,r11,r3,asr #16
    add     ip,ip,r7,asr #16
    mov     r11,r11,asr #1
    mov     ip,ip,asr #1
    strb    ip,[r1,#2]
    strb    r11,[r1],#4
.endm
.Lloop:
    two 0
    two 1
    cmp     r1,r2
    blo     .Lloop
    pop     {r4-r11,pc}
.purgem one
.purgem two
.size s38_pack,.-s38_pack
.ltorg
.section .note.GNU-stack,"",%progbits
