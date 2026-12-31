/* SPDX-License-Identifier: GPL-2.0-or-later
 * Raw ARM946E-S translation of the complete eight-pixel group from
 * sf_store(). Source RGB is unaligned, destination RGBY is word aligned.
 * Each input contributes exactly ((218*R+732*G+74*B+512)>>10).
 */
.syntax unified
.arm
.text
.align 2
.type sf21_store, %function
sf21_store:
    push {r4-r11,lr}
    ldr r4,[sp,#36]
    ldr r5,[sp,#40]
    ldr r6,=218 | (732 << 16)
    mov r7,#74
.Lsf_group:
    ldr r11,[r3]
.rept 8
    ldrb r8,[r0],#3
    ldrb r9,[r0,#-2]
    ldrb r10,[r0,#-1]
    smulbb ip,r8,r6
    orr lr,r8,r9,lsl #8
    smlabt ip,r9,r6,ip
    orr lr,lr,r10,lsl #16
    smlabb ip,r10,r7,ip
    add ip,ip,#512
    mov ip,ip,lsr #10
    orr lr,lr,ip,lsl #24
    cmp ip,#116
    str lr,[r1],#4
    blo 1f
    cmp r8,r9
    movlo r8,r9
    cmp r8,r10
    movlo r8,r10
    cmp r8,#185
    blo 1f
    add r8,r8,r8
    add ip,ip,ip
    ldrh r8,[r4,r8]
    ldrh ip,[r5,ip]
    mov lr,#2048
    smlabb ip,r8,ip,lr
    add r11,r11,ip,lsr #12
1:
.endr
    cmp r1,r2
    str r11,[r3],#4
    blo .Lsf_group
    pop {r4-r11,pc}
.size sf21_store,.-sf21_store
.ltorg

/* 7x7 unsharp low pass for complete groups of four columns. The
 * sliding horizontal sum feeds two packed vertical 16-bit lanes.
 * Each input has at most 255 units of brightness. Vertical sums are
 * positive, include the outgoing row and are bounded by 49*255. */
.align 2
.type sf21_sharp,%function
sf21_sharp:
    push {r4-r11,lr}
    mov r4,#0
    add r3,r0,r3,lsl #2
    add r5,r0,#24
    ldmia r0,{r6-r11}
.irp i,r6,r7,r8,r9,r10,r11
    add r4,r4,\i,lsr #24
.endr
.Ls21sharp:
    ldmia r0!,{r6-r9}
    ldmia r5!,{r10-r12,lr}
    add r4,r4,r10,lsr #24
    mov r10,r4
    sub r4,r4,r6,lsr #24
    ldr r6,[r1]
    add r4,r4,r11,lsr #24
    ldr r11,[r2]
    orr r10,r10,r4,lsl #16
    sub r4,r4,r7,lsr #24
    sub r6,r6,r11
    ldr r7,[r1,#4]
    add r6,r6,r10
    add r4,r4,r12,lsr #24
    ldr r11,[r2,#4]
    mov r12,r4
    sub r4,r4,r8,lsr #24
    add r4,r4,lr,lsr #24
    sub r7,r7,r11
    orr r11,r12,r4,lsl #16
    add r7,r7,r11
    sub r4,r4,r9,lsr #24
    cmp r0,r3
    stmia r1!,{r6,r7}
    stmia r2!,{r10,r11}
    blo .Ls21sharp
    pop {r4-r11,pc}
.size sf21_sharp,.-sf21_sharp

/* ARM946-E uses the second operand as the variable-latency multiplier.
 * Keep the LCG constant in that position. Parameters are src, local,
 * out, count, shape-dependent normalization, seed, sharpen and texture.
 * Preserve the same series of three draws and both fixed-point biases. */
.align 2
.type sf21_detail,%function
sf21_detail:
    push {r4-r11,lr}
    ldr r4,[sp,#36]
    ldr r5,[sp,#40]
    ldr r6,[sp,#44]
    ldr r7,[sp,#48]
    ldr r8,=1664525
    ldr r9,=1013904223
    ldr lr,=24575
    add r0,r0,#3
.Ls21detail:
    mla r10,r5,r8,r9
    ldrh r11,[r1],#2
    ldrb ip,[r0],#4
    mla r5,r10,r8,r9
    mul r11,r4,r11
    rsb r10,lr,r10,lsr #18
    add r10,r10,r5,lsr #18
    mla r5,r8,r5,r9
    add r11,r11,#129024
    mov r11,r11,lsr #18
    rsb r11,r11,ip,lsl #2
    add ip,ip,ip
    ldrh ip,[r7,ip]
    add r10,r10,r5,lsr #18
    add r11,r11,r11
    mul r10,ip,r10
    ldrsh r11,[r6,r11]
    add r10,r10,#32768
    add r10,r11,r10,asr #16
    subs r3,r3,#1
    str r10,[r2],#4
    bne .Ls21detail
    mov r0,r5
    pop {r4-r11,pc}
.size sf21_detail,.-sf21_detail
.ltorg
