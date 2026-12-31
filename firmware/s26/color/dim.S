/* SPDX-License-Identifier: GPL-2.0-or-later
 * Exact clamp and byte conversion for tiles with zero halation.
 * Range including custom film tables is [-160,415] after ASR #8.
 * Keep the immutable table in reach of ADR: no additional relocations. */
    adr r3,.Lsf25clip+160
    ldr ip,[sp,#40]
    movs ip,ip,lsl #30
    beq .Ldim4
    cmp ip,#0x80000000
    beq .Ldim2
    blo .Ldim1
    b .Ldim3
.macro sf26dim
    ldrb r8,[r0],#4
    ldrb r9,[r0,#-3]
    ldrb r10,[r0,#-2]
    ldr r8,[r4,r8,lsl #2]
    ldr r9,[r5,r9,lsl #2]
    ldr r10,[r6,r10,lsl #2]
    add ip,r8,r9
    add ip,ip,r10
    mov ip,ip,lsl #15
    add ip,r7,ip,lsr #14
    ldrh lr,[ip]
    ldr r11,[r2],#4
    subs lr,lr,lr,lsr #8
    cmpne lr,#65280
    addne lr,lr,r8,asr #17
    add r8,lr,r11
    ldrh lr,[ip,#2]
    ldrb r8,[r3,r8,asr #8]
    subs lr,lr,lr,lsr #8
    cmpne lr,#65280
    addne lr,lr,r9,asr #17
    add r9,lr,r11
    ldrh lr,[ip,#4]
    ldrb r9,[r3,r9,asr #8]
    subs lr,lr,lr,lsr #8
    cmpne lr,#65280
    addne lr,lr,r10,asr #17
    add lr,lr,r11
    ldrb lr,[r3,lr,asr #8]
    strb r8,[r1],#3
    strb r9,[r1,#-2]
    strb lr,[r1,#-1]
.endm
.Ldim4:
    sf26dim
.Ldim3:
    sf26dim
.Ldim2:
    sf26dim
.Ldim1:
    sf26dim
.purgem sf26dim
    ldr ip,[sp]
    cmp r0,ip
    bne .Ldim4
    add sp,sp,#4
    pop {r4-r11,pc}
.Lsf25clip:
    .fill 160,1,0
    .set sf25byte,0
.rept 256
    .byte sf25byte
    .set sf25byte,sf25byte+1
.endr
    .fill 160,1,255
