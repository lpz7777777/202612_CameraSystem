/* SPDX-License-Identifier: GPL-2.0-or-later
 * S27, ARMv5TE. Two LCG triples per loop; no destination is also Rm.
 * The fixed 24-bit multiplier remains Rs for all six MLAs. Independent
 * loads hide latency. Each grain texture value occupies a whole word. */
    push {r4-r11,lr}
    add ip,sp,#36
    ldmia ip,{r4-r7}
    ldr r8,=1664525
    ldr r9,=1013904223
    ldr lr,=24575
    add r0,r0,#3
    tst r3,#1
    bne .L25odd
.macro sf25detail
    mla r10,r5,r8,r9
    ldrh r11,[r1],#2
    mla ip,r10,r8,r9
    mul r11,r4,r11
    rsb r10,lr,r10,lsr #18
    mla r5,ip,r8,r9
    add r10,r10,ip,lsr #18
    ldrb ip,[r0],#4
    add r11,r11,#129024
    mov r11,r11,lsr #18
    rsb r11,r11,ip,lsl #2
    ldr ip,[r7,ip,lsl #2]
    add r11,r11,r11
    add r10,r10,r5,lsr #18
    ldrsh r11,[r6,r11]
    mul r10,ip,r10
    add r10,r10,#32768
    add r10,r11,r10,asr #16
    str r10,[r2],#4
.endm
.L25even:
    sf25detail
.L25odd:
    sf25detail
    subs r3,r3,#2
    bgt .L25even
.purgem sf25detail
    mov r0,r5
    pop {r4-r11,pc}
.size sf21_detail,.-sf21_detail
.ltorg
/* Sign-safe fast path. Inputs stay within signed halfwords, and the
 * preloaded accumulator includes both the rounded sharpness and the
 * one half unit used when truncating a signed grain product. */
.type sf26_detail,%function
sf26_detail:
    push {r4-r11,lr}
    add ip,sp,#36
    ldmia ip,{r4-r7}
    ldr r8,=1664525
    ldr r9,=1013904223
    ldr lr,=24575
    add r0,r0,#3
    movs ip,r3,lsl #30
    beq .L26four
    cmp ip,#0x80000000
    beq .L26two
    blo .L26one
    b .L26three
.macro sf26detail
    mla r10,r5,r8,r9
    ldrh r11,[r1],#2
    mla ip,r10,r8,r9
    mul r11,r4,r11
    rsb r10,lr,r10,lsr #18
    mla r5,ip,r8,r9
    add r10,r10,ip,lsr #18
    ldrb ip,[r0],#4
    add r11,r11,#129024
    mov r11,r11,lsr #18
    rsb r11,r11,ip,lsl #2
    ldr ip,[r7,ip,lsl #2]
    ldr r11,[r6,r11,lsl #2]
    add r10,r10,r5,lsr #18
    smlabb r10,ip,r10,r11
    mov r10,r10,asr #16
    str r10,[r2],#4
.endm
.L26four:
    sf26detail
.L26three:
    sf26detail
.L26two:
    sf26detail
.L26one:
    sf26detail
    subs r3,r3,#4
    bgt .L26four
.purgem sf26detail
    mov r0,r5
    pop {r4-r11,pc}
.size sf26_detail,.-sf26_detail
.ltorg
