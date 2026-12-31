/* SPDX-License-Identifier: GPL-2.0-or-later
 * Four aligned Q12 samples at a time. Each halfword multiply accumulates
 * independently into a full word, including the rounding bias. */
.syntax unified
.arm
.text
.align 2
.type sf28_mix, %function
sf28_mix:
    push {r4-r11,lr}
    ldr r4,[sp,#36]
    mov r5,#8
.L28mix:
    ldmia r0!,{r6,r7}
    ldmia r1!,{r8,r9}
    smlabb r10,r6,r4,r5
    smlatb r11,r6,r4,r5
    smlabb ip,r7,r4,r5
    smlatb lr,r7,r4,r5
    smlabt r10,r8,r4,r10
    smlatt r11,r8,r4,r11
    smlabt ip,r9,r4,ip
    smlatt lr,r9,r4,lr
    mov r10,r10,lsr #4
    mov r11,r11,lsr #4
    mov ip,ip,lsr #4
    mov lr,lr,lsr #4
    subs r3,r3,#4
    stmia r2!,{r10,r11,ip,lr}
    bgt .L28mix
    pop {r4-r11,pc}
.size sf28_mix,.-sf28_mix

/* Accumulate the two lanes with the same vertical kernel coefficient.
 * Both source and gain are nonnegative and fit a signed halfword. */
.align 2
.type sf28_accum, %function
sf28_accum:
    push {r4-r11,lr}
.L28accum:
    ldmia r1!,{r4,r5,r6,r7}
    ldmia r0,{r8,r9,r10,r11}
    smlabb r8,r4,r3,r8
    smlatb r9,r4,r3,r9
    smlabb r10,r5,r3,r10
    smlatb r11,r5,r3,r11
    stmia r0!,{r8,r9,r10,r11}
    ldmia r0,{r8,r9,r10,r11}
    smlabb r8,r6,r3,r8
    smlatb r9,r6,r3,r9
    smlabb r10,r7,r3,r10
    smlatb r11,r7,r3,r11
    subs r2,r2,#8
    stmia r0!,{r8,r9,r10,r11}
    bgt .L28accum
    pop {r4-r11,pc}
.size sf28_accum,.-sf28_accum
