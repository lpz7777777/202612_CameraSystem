/* SPDX-License-Identifier: GPL-2.0-or-later
 * Active band. All clipped channels share the same table as a dark band.
 * The fringe mixes toward 65280 with a gain strictly below one. */
.Lnextpixel:
    ldr r11,[r3],#4
    ldrb r8,[r0],#4
    ldrb r9,[r0,#-3]
    ldrb r10,[r0,#-2]
    cmp r11,#0
    beq .Llookup
    ldrb lr,[r0,#-1]
    cmp lr,#116
    blo .Lglow
    cmp r8,r9
    movhs ip,r8
    movlo ip,r9
    cmp ip,r10
    movlo ip,r10
    cmp ip,#185
    blo .Lglow
    ldr r11,[sp,#56]
    ldr ip,[r11,ip,lsl #2]
    ldr lr,[r11,lr,lsl #2]
    mov r11,#2048
    smlabt lr,ip,lr,r11
    ldr r11,[r3,#-4]
    subs r11,r11,lr,lsr #12
    movls r11,#0
    bls .Llookup
.Lglow:
    ldr lr,[sp,#52]
    mov ip,#2048
    smlabb r11,lr,r11,ip
    mov r11,r11,lsr #12
.Llookup:
    ldr r8,[r4,r8,lsl #2]
    ldr r9,[r5,r9,lsl #2]
    ldr r10,[r6,r10,lsl #2]
    add ip,r8,r9
    add ip,ip,r10
    mov ip,ip,lsl #15
    add ip,r7,ip,lsr #14
    cmp r11,#0
    adr r4,.Lsf25clip+160
    bne .Lbright
    ldrh lr,[ip]
    ldr r11,[r2],#4
    subs lr,lr,lr,lsr #8
    cmpne lr,#65280
    addne lr,lr,r8,asr #17
    add r8,lr,r11
    ldrh lr,[ip,#2]
    ldrb r8,[r4,r8,asr #8]
    subs lr,lr,lr,lsr #8
    cmpne lr,#65280
    addne lr,lr,r9,asr #17
    add r9,lr,r11
    ldrh lr,[ip,#4]
    ldrb r9,[r4,r9,asr #8]
    subs lr,lr,lr,lsr #8
    cmpne lr,#65280
    addne lr,lr,r10,asr #17
    add lr,lr,r11
    ldrb lr,[r4,lr,asr #8]
    strb r8,[r1],#3
    strb r9,[r1,#-2]
    strb lr,[r1,#-1]
.Ladvance:
    ldr lr,[sp]
    sub r4,r5,#1024
    cmp r0,lr
    bne .Lnextpixel
    add sp,sp,#4
    pop {r4-r11,pc}
.macro bright offset, shift, weight
    ldrh lr,[ip,#(\shift*2)]
    subs lr,lr,lr,lsr #8
    cmpne lr,#65280
    addne lr,lr,\offset,asr #17
    rsb \offset,lr,#65280
    mla \offset,\weight,\offset,r5
    add lr,lr,r11
    add lr,lr,\offset,asr #12
    ldrb lr,[r4,lr,asr #8]
    strb lr,[r1],#1
.endm
.Lbright:
    mov r6,r11
    mov r5,#2048
    ldr r11,[r2],#4
    bright r8,0,r6
    ldr r8,=1229
    smlabb r8,r6,r8,r5
    mov r8,r8,lsr #12
    bright r9,1,r8
    ldr r8,=532
    smlabb r8,r6,r8,r5
    mov r8,r8,lsr #12
    bright r10,2,r8
    ldr r5,[sp,#44]
    add r6,r5,#2048
    add r5,r5,#1024
    b .Ladvance
.purgem bright
