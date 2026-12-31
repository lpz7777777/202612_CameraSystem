/* SPDX-License-Identifier: GPL-2.0-or-later
 * ARMv5TE specialization of the two 8-bit ISLOW passes in IJG 10.
 * Each 1-D odd-part coefficient below is expanded from the integer
 * butterfly, including all asymmetries introduced by the IJG rounding.
 * Input differences fit signed 16 bits even in pass two (row scaling 4).
 * Q13*Q2 pass two products are accumulated in signed 32 bits.
 */
.syntax unified
.arm
.section .text.jpeg_fdct_islow,"ax",%progbits
.align 2
.global jpeg_fdct_islow
.type jpeg_fdct_islow, %function
.macro pair j, sum, diff, column
.if \column
    ldr \diff, [r0,#(\j*32)]
    ldr lr, [r0,#((7-\j)*32)]
.else
    ldrb \diff, [ip,#\j]
    ldrb lr, [ip,#(7-\j)]
.endif
    add \sum, \diff, lr
    sub \diff, \diff, lr
.endm
.macro pass stride, bits
    add ip, r4,r7
    sub r4, r4,r7
    add lr, r5,r6
    sub r5, r5,r6
.if \stride == 4
    add r6, ip,lr
    sub r7, ip,lr
    sub r6, r6,#1024
    mov r6, r6,lsl #2
    mov r7, r7,lsl #2
.else
    add ip, ip,#2
    add r6, ip,lr
    sub r7, ip,lr
    mov r6, r6,asr #2
    mov r7, r7,asr #2
.endif
    str r6, [r0]
    str r7, [r0,#(4*\stride)]
    ldr r6, =10703 | (4433 << 16)
    mov lr, #(1<<(\bits-1))
    smlabb ip, r4,r6,lr
    smlabt r7, r4,r6,lr
    smlabt ip, r5,r6,ip
    sub r7, r7,r5
    rsb r5,r5,#0
    smlabb r7, r5,r6,r7
    mov ip, ip,asr #\bits
    mov r7, r7,asr #\bits
    str ip, [r0,#(2*\stride)]
    str r7, [r0,#(6*\stride)]
    orrs r4,r8,r9
    orrseq r4,r10,r11
    beq 1f
    ldr r4, =11363 | (9633 << 16)
    ldr r5, =6437 | (2260 << 16)
    ldr r6, =(65536-11362) | ((65536-6436) << 16)
    ldr r7, =(65536-2259) | (2261 << 16)

    smlabb ip,r8,r4,lr
    smlabt ip,r9,r4,ip
    smlabb ip,r10,r5,ip
    smlabt ip,r11,r5,ip
    mov ip,ip,asr #\bits
    str ip,[r0,#\stride]

    smlabt ip,r8,r4,lr
    smlabb ip,r9,r7,ip
    smlabb ip,r10,r6,ip
    smlabt ip,r11,r6,ip
    mov ip,ip,asr #\bits
    str ip,[r0,#(3*\stride)]

    smlabb ip,r8,r5,lr
    smlabb ip,r9,r6,ip
    smlabt ip,r10,r7,ip
    smlabt ip,r11,r4,ip
    mov ip,ip,asr #\bits
    str ip,[r0,#(5*\stride)]

    smlabt ip,r8,r5,lr
    smlabt ip,r9,r6,ip
    smlabt ip,r10,r4,ip
    rsb r11,r11,#0
    smlabb ip,r11,r4,ip
    mov ip,ip,asr #\bits
    str ip,[r0,#(7*\stride)]
    b 2f
1:
    str r4,[r0,#\stride]
    str r4,[r0,#(3*\stride)]
    str r4,[r0,#(5*\stride)]
    str r4,[r0,#(7*\stride)]
2:
.endm
jpeg_fdct_islow:
    push {r4-r11, lr}
    add r3,r0,#256
.Lrow:
    ldr ip,[r1],#4
    add ip,ip,r2
    pair 0,r4,r8,0
    pair 1,r5,r9,0
    pair 2,r6,r10,0
    pair 3,r7,r11,0
    pass 4,11
    add r0,r0,#32
    cmp r0,r3
    bne .Lrow
    sub r0,r0,#256
    add r3,r0,#32
.Lcol:
    pair 0,r4,r8,1
    pair 1,r5,r9,1
    pair 2,r6,r10,1
    pair 3,r7,r11,1
    pass 32,15
    add r0,r0,#4
    cmp r0,r3
    bne .Lcol
    pop {r4-r11, pc}
.size jpeg_fdct_islow, .-jpeg_fdct_islow
