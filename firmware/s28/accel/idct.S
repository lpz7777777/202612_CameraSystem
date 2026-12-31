/* SPDX-License-Identifier: GPL-2.0-or-later
 * IJG 10 ISLOW, signed mod-32 dequantization and butterfly. The AC high
 * half can independently vanish on each axis. Never narrow a dequantized
 * coefficient or the first-pass output to a packed halfword.
 * r0 block, r1 quant[64], r2 output rows, r3 column, stack range pointer / 4x4 prefix proof.
 * Local 64-word tile at sp+16. S28 row loads use its natural order. */
.syntax unified
.arm
.section .text.s28_idct,"ax",%progbits
.align 2
.global s28_idct
.type s28_idct,%function

.macro deq i, dest
    ldrh ip,[r1,#(2*\i)]
    mul \dest,ip,\dest
.endm

/* Transformation takes x0..7 in r4..r11. Results are even 0..3 in
 * r8,r6,r4,r10 and odd 0..3 in r5,r7,r9,r11. Full path expands only
 * the even submatrix, retaining the 10703/-10704 asymmetry. */
/* Delay neither rounding nor saturation. Horizontal output previously
 * used ((E+O)<<4)>>22, so scale the full linear map and bias by 16.
 * Arithmetic remains modulo 2^32 including extreme input values. */
.macro calc bias, small=0, preshift=0
    mov r4,r4,lsl #(13+\preshift)
.if \bias == 1024
    add r4,r4,#1024
.else
    add r4,r4,#(512<<22)
    add r4,r4,#(1<<21)
.endif
.if !\small
.if \bias == 1024
    cmp r3,#0
.else
    orrs ip,r8,r9
    orrseq ip,r10,r11
.endif
    beq .Lshort\@

    add ip,r4,r8,lsl #(13+\preshift)
    sub r4,r4,r8,lsl #(13+\preshift)
    ldr lr,=(10703 << \preshift)
    mul r8,lr,r6
    ldr lr,=(4433 << \preshift)
    mla r8,lr,r10,r8
    mul r6,lr,r6
    ldr lr,=(-10704 << \preshift)
    mla r6,lr,r10,r6
    sub r10,ip,r8
    add r8,ip,r8
    sub ip,r4,r6
    add r6,r4,r6
    mov r4,ip

    add ip,r11,r7
    add lr,r9,r5
    add r0,ip,lr
    ldr r1,=(9633 << \preshift)
    mul r0,r1,r0
    ldr r1,=(-16069 << \preshift)
    mla ip,r1,ip,r0
    ldr r1,=(-3196 << \preshift)
    mla lr,r1,lr,r0
    ldr r1,=(-7373 << \preshift)
    add r0,r11,r5
    mul r0,r1,r0
    add r3,r0,ip
    add r0,r0,lr
    ldr r1,=(2446 << \preshift)
    mla r11,r1,r11,r3
    ldr r1,=(12299 << \preshift)
    mla r5,r1,r5,r0
    add r0,r9,r7
    ldr r1,=(-20995 << \preshift)
    mul r0,r1,r0
    add r3,r0,lr
    add r0,r0,ip
    ldr r1,=(16819 << \preshift)
    mla r9,r1,r9,r3
    ldr r1,=(25172 << \preshift)
    mla r7,r1,r7,r0
    b .Lemit\@
.endif
.Lshort\@:
    ldr ip,=(10703 << \preshift)
    ldr lr,=(4433 << \preshift)
    mul ip,r6,ip
    mul lr,r6,lr
    add r8,r4,ip
    sub r10,r4,ip
    add r6,r4,lr
    sub r4,r4,lr
    ldr r0,=(6437 << \preshift)
    ldr r1,=(2260 << \preshift)
    mul r9,r0,r5
    mul r11,r1,r5
    ldr r0,=(-11362 << \preshift)
    ldr r1,=(-6436 << \preshift)
    mla r9,r0,r7,r9
    mla r11,r1,r7,r11
    ldr r0,=(9633 << \preshift)
    ldr r1,=(11363 << \preshift)
    mul ip,r0,r5
    mul r5,r1,r5
    ldr r1,=(-2259 << \preshift)
    mla r5,r0,r7,r5
    mla r7,r1,r7,ip
.Lemit\@:
.endm

.macro store i,e,o
    add ip,\e,\o
    sub lr,\e,\o
    mov ip,ip,asr #11
    mov lr,lr,asr #11
    str ip,[r2,#(32*\i)]
    str lr,[r2,#(32*(7-\i))]
.endm

.macro emit i,e,o
    add ip,\e,\o
    sub lr,\e,\o
    ldrb ip,[r1,ip,lsr #22]
    ldrb lr,[r1,lr,lsr #22]
    strb ip,[r2,#\i]
    strb lr,[r2,#(7-\i)]
.endm

s28_idct:
    push {r4-r11,lr}
    sub sp,sp,#272
    str r2,[sp,#8]
    str r3,[sp,#12]
    add r2,sp,#16
    ldr r3,[sp,#312]
    cmp r3,#0
    bne .Lsmall
.Lcolumn:
    /* Two aligned vector reads in place of eight scattered coefficients
     * and eight scattered multiplier words. Unsigned 16-bit DQTs that
     * exceed signed halfword range go through the same full-width MUL. */
    ldr r3,[r1,#128]
    ldmia r0,{r5,r7,r9,r11}
    cmp r3,#0
    bne .Lwide
    orrs r3,r9,r11
    orrseq lr,r7,r5,lsr #16
    bne .Lactive
    ldrh r6,[r1]
    smulbb r4,r6,r5
.Ldc:
    mov r4,r4,lsl #2
    str r4,[r2]
    str r4,[r2,#32]
    str r4,[r2,#64]
    str r4,[r2,#96]
    str r4,[r2,#128]
    str r4,[r2,#160]
    str r4,[r2,#192]
    str r4,[r2,#224]
    b .Lnext_col
.Lactive:
    ldmia r1,{r6,r8,r10,ip}
    smulbb r4,r6,r5
    smultt r5,r6,r5
    smulbb r6,r8,r7
    smultt r7,r8,r7
    cmp r3,#0
    beq .Lcol_ac
    smulbb r8,r10,r9
    smultt r9,r10,r9
    smulbb r10,ip,r11
    smultt r11,ip,r11
.Lcol_ac:
    stmia sp,{r0,r1}
    calc 1024
    store 0,r8,r5
    store 1,r6,r7
    store 2,r4,r9
    store 3,r10,r11
    ldmia sp,{r0,r1}
.Lnext_col:
    add r0,r0,#16
    add r1,r1,#16
    add r2,r2,#4
    sub ip,r2,#48
    cmp ip,sp
    bne .Lcolumn
    b .Lrows
.Lsmall:
    ldrsh r4,[r0]
    ldrsh r5,[r0,#2]
    ldrsh r6,[r0,#4]
    ldrsh r7,[r0,#6]
    deq 0,r4
    deq 1,r5
    deq 2,r6
    deq 3,r7
    stmia sp,{r0,r1}
    calc 1024,1
    store 0,r8,r5
    store 1,r6,r7
    store 2,r4,r9
    store 3,r10,r11
    ldmia sp,{r0,r1}
    add r0,r0,#16
    add r1,r1,#16
    add r2,r2,#4
    add ip,sp,#28
    cmp r2,ip
    bne .Lsmall
    ldrsh r4,[r0]
    deq 0,r4
    mov r4,r4,lsl #13
    mov r4,r4,asr #11
    .irp y,0,1,2,3,4,5,6,7
    str r4,[r2,#(32*\y)]
    .endr
.Lsmallrows:
    add r0,sp,#16
    ldr r1,[sp,#308]
    ldr r2,[sp,#8]
    str r1,[sp,#4]
.Lsmallrow:
    ldmia r0,{r4-r7}
    add r0,r0,#32
    ldr r3,[sp,#12]
    ldr ip,[r2],#4
    stmia sp,{r0-r2}
    add r2,ip,r3
    calc 0,1,4
    ldr r1,[sp,#4]
    emit 0,r8,r5
    emit 1,r6,r7
    emit 2,r4,r9
    emit 3,r10,r11
    ldmia sp,{r0-r2}
    add ip,sp,#272
    cmp r0,ip
    bne .Lsmallrow
    add sp,sp,#272
    pop {r4-r11,pc}
.Lrows:
    add r0,sp,#16
    ldr r1,[sp,#308]
    ldr r2,[sp,#8]
    str r1,[sp,#4]
.Lrow:
    ldmia r0!,{r4-r11}
    ldr r3,[sp,#12]
    ldr ip,[r2],#4
    stmia sp,{r0-r2}
    add r2,ip,r3
    calc 0,0,4
    ldr r1,[sp,#4]
    emit 0,r8,r5
    emit 1,r6,r7
    emit 2,r4,r9
    emit 3,r10,r11
    ldmia sp,{r0-r2}
    add ip,sp,#272
    cmp r0,ip
    bne .Lrow
    add sp,sp,#272
    pop {r4-r11,pc}
.Lwide:
    ldrsh r4,[r0]
    ldrsh r5,[r0,#2]
    ldrsh r6,[r0,#4]
    ldrsh r7,[r0,#6]
    ldrsh r8,[r0,#8]
    ldrsh r9,[r0,#10]
    ldrsh r10,[r0,#12]
    ldrsh r11,[r0,#14]
    orr ip,r8,r9
    orr lr,r10,r11
    orrs r3,ip,lr
    deq 0,r4
    orrseq ip,r5,r6
    orrseq ip,ip,r7
    beq .Ldc
    deq 1,r5
    deq 2,r6
    deq 3,r7
    deq 4,r8
    deq 5,r9
    deq 6,r10
    deq 7,r11
    b .Lcol_ac
.size s28_idct,.-s28_idct
.ltorg

.section .text.s28_zero4,"ax",%progbits
.align 2
.global s28_zero4
.type s28_zero4,%function
s28_zero4:
    push {r4-r7}
    .irp n,r1,r2,r3,r4,r5,r6,r7,ip
    mov \n,#0
    .endr
    .rept 16
    stmia r0!,{r1-r7,ip}
    .endr
    pop {r4-r7}
    bx lr
.size s28_zero4,.-s28_zero4
