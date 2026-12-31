/* SPDX-License-Identifier: GPL-2.0-or-later
 * S29 host-emulated experiment derived from firmware/s15/jpeg/convert.S.
 * ARMv5TE little-endian. Never linked with Studio. No hardware accesses.
 * int pack_*(uint8_t *src_rgb, uint32_t *dst_words, unsigned pixels)
 * Requires disjoint, sufficiently sized buffers. Nonzero rows, no odd tail.
 */
.syntax unified
.arm
.text
.align 2

.macro pixel target,odd
    ldrb r5,[r0],#3
    ldrb r6,[r0,#-2]
    ldrb r7,[r0,#-1]
    sub r5,r5,r6
    sub r7,r7,r6
    smulbb lr,r5,r8
    smlabt lr,r7,r8,lr
    add lr,lr,#32768
    add r6,r6,lr,asr #16
.if \odd
    orr \target,\target,r6,lsl #24
.else
    mov \target,r6,lsl #8
.endif
.endm

.macro pair target,bias,center
    pixel \target,0
    smlabb r11,r5,r9,r10
    smlabt r12,r7,r9,r10
    add r11,r11,r7,lsl #15
    add r12,r12,r5,lsl #15
    pixel \target,1
    smlabb lr,r5,r9,r10
    smlabt r6,r7,r9,r10
    add lr,lr,r7,lsl #15
    add r6,r6,r5,lsl #15
    lsr lr,lr,#16
    lsr r6,r6,#16
    add r11,r11,lr,lsl #16
    add r12,r12,r6,lsl #16
.if \bias
    add r11,r11,#65536
    add r12,r12,#65536
.endif
    orr \target,\target,r11,lsr #17
    lsr r12,r12,#17
    orr \target,\target,r12,lsl #16
.if \center
    eor \target,\target,#0x80
    eor \target,\target,#0x800000
.endif
.endm

.macro converter name,center
.global \name
.type \name,%function
\name:
    cmp r0,#0
    cmpne r1,#0
    cmpne r2,#0
    beq 2f
    orr r3,r1,r2
    tst r3,#3
    bne 2f
    cmp r2,#5184
    bhi 2f
    push {r4-r11,lr}
    mov r4,r2
    ldr r8,=19595 | (7471 << 16)
    ldr r9,=(65536 - 11058) | ((65536 - 5329) << 16)
    ldr r10,=8421375
1:  pair r2,0,\center
    pair r3,1,\center
    stmia r1!,{r2,r3}
    subs r4,r4,#4
    bne 1b
    mov r0,#1
    pop {r4-r11,pc}
2:  mov r0,#0
    bx lr
.size \name,.-\name
.endm

converter pack_unsigned,0
converter pack_centered,1
.ltorg
