/* SPDX-License-Identifier: GPL-2.0-or-later
 * Only for the non-mono, zero-halation benchmark. Replace explicit sorting
 * with six pre-expanded chroma matrices for the six channel orderings. */
.syntax unified
.text
.arm
.global fast6
.type fast6,%function
fast6:
    push {r4-r11,lr}
    ldr r4,[sp,#36]
    ldr r9,=(3483 | (11718 << 16))
    add r11,r0,#4096
    add r11,r11,#1280
1:
    ldrb r5,[r1],#4
    ldrb r6,[r1,#-3]
    ldrb r7,[r1,#-2]
    mov r10,#8192
    smlabb r10,r5,r9,r10
    smlabt r10,r6,r9,r10
    ldr ip,=1183
    smlabb r10,r7,ip,r10
    mov r10,r10,lsr #14
    add r10,r0,r10,lsl #4
    add r8,r0,#4096
    cmp r5,r6
    addhs r8,r8,#32
    cmp r5,r7
    addhs r8,r8,#64
    cmp r6,r7
    addhs r8,r8,#128
    /* Reload the common detail from the same address for channels G/B. */
.macro tint k
    ldr ip,[r8,#(8*\k)]
    ldr lr,[r10,#(4*\k)]
    smlabb lr,r5,ip,lr
    smlabt lr,r6,ip,lr
    ldr ip,[r8,#(8*\k+4)]
    smlabb lr,r7,ip,lr
.if \k == 0
    ldr ip,[r3],#4
.else
    ldr ip,[r3,#-4]
.endif
    add lr,lr,ip,lsl #6
    ldrb lr,[r11,lr,asr #14]
    strb lr,[r2],#1
.endm
    tint 0
    tint 1
    tint 2
.purgem tint
    subs r4,r4,#1
    bne 1b
    pop {r4-r11,pc}
.size fast6,.-fast6
