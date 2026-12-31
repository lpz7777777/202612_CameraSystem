/* SPDX-License-Identifier: GPL-2.0-or-later
 * RGB output of complete groups of four 4:2:2 pairs. Per pair R and B
 * are already range-limit pointers, G is formed once using a signed
 * shift of the sum. Use byte loads and stores even for unaligned rows. */
.syntax unified
.arm
.section .text.s27_unpack,"ax",%progbits
.align 2
.global s27_unpack
.type s27_unpack,%function
.macro decode_pair
    ldrb r10,[r1],#1
    ldrb r11,[r2],#1
    ldr ip,[r8,r10,lsl #2]
    ldr lr,[r7,r11,lsl #2]
    ldr r10,[r6,r10,lsl #2]
    ldr r11,[r5,r11,lsl #2]
    add ip,ip,lr
    ldrb r4,[r0],#1
    add ip,r9,ip,asr #16
    ldrb lr,[r11,r4]
    strb lr,[r3],#1
    ldrb lr,[ip,r4]
    strb lr,[r3],#1
    ldrb lr,[r10,r4]
    strb lr,[r3],#1
    ldrb r4,[r0],#1
    ldrb r11,[r11,r4]
    ldrb ip,[ip,r4]
    ldrb r10,[r10,r4]
    strb r11,[r3],#1
    strb ip,[r3],#1
    strb r10,[r3],#1
.endm
s27_unpack:
    push {r4-r11,lr}
    ldr r4,[sp,#36]
    ldr r9,[sp,#40]
    ldmia r4,{r5-r8}
.Lnext:
    .rept 4
    decode_pair
    .endr
    ldr lr,[sp,#44]
    cmp r0,lr
    bne .Lnext
    pop {r4-r11,pc}
.size s27_unpack,.-s27_unpack
