/* SPDX-License-Identifier: GPL-2.0-or-later
 * ARMv5TE, complete pairs only. RGB888 -> Y, Cb, Cr on the same
 * integer grid as s12_422. Inputs are bytes (no alignment requirements).
 * Packed pairs in r8, r9 are signed halfword matrix coefficients.
 */
.syntax unified
.arm
.section .text.s14_422,"ax",%progbits
.align 2
.global s14_422
.type s14_422, %function
s14_422:
    push {r4-r11,lr}
    ldr r4,[sp,#36]
    ldr r8,=19595 | (7471 << 16)
    ldr r9,=(65536 - 11058) | ((65536 - 5329) << 16)
    ldr r10,=8421375
.macro luma
    ldrb r5,[r0],#3
    ldrb r6,[r0,#-2]
    ldrb r7,[r0,#-1]
    sub r5,r5,r6
    sub r7,r7,r6
    smulbb lr,r5,r8
    smlabt lr,r7,r8,lr
    add lr,lr,#32768
    add r6,r6,lr,asr #16
    strb r6,[r1],#1
.endm
.macro pair bias
    luma
    smlabb r11,r5,r9,r10
    smlabt r12,r7,r9,r10
    add r11,r11,r7,lsl #15
    add r12,r12,r5,lsl #15
    luma
    smlabb lr,r5,r9,r10
    smlabt r6,r7,r9,r10
    add lr,lr,r7,lsl #15
    add r6,r6,r5,lsl #15
    /* Retain the fractional part of one sample. It cannot carry since
     * the second sample has already been rounded to an integer. */
    lsr lr,lr,#16
    lsr r6,r6,#16
    add r11,r11,lr,lsl #16
    add r12,r12,r6,lsl #16
.if \bias
    add r11,r11,#65536
    add r12,r12,#65536
.endif
    lsr r11,r11,#17
    lsr r12,r12,#17
    strb r11,[r2],#1
    strb r12,[r3],#1
.endm
1:  pair 0
    pair 1
    subs r4,r4,#4
    bne 1b
    pop {r4-r11,pc}
.size s14_422,.-s14_422
.ltorg
