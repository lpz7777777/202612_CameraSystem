/* SPDX-License-Identifier: GPL-2.0-or-later
 * ARM946E-S fast path for one scan-order JBLOCK, identical bit order,
 * signed amplitude coding, residual bits and FF stuffing as S15/S16.
 * The entry gate checks 400 bytes of contiguous output. At most 64
 * symbols of <=25 bits each, plus 7 residual bits, can produce 200
 * bytes, each followed by at most one 00 stuffing byte. Failed attempts
 * never commit state. IJG's general encoder rewrites from the old cursor.
 * Inputs: r0 working_state*, r1 block, r2 last_dc, r3 dc table, stack ac.
 */
.syntax unified
.arm
.text
.align 2
.type s21_pack,%function
.macro s21flush
    cmp r5,#8
    blo 2f
1:
    sub r5,r5,#8
    mov ip,r6,lsr r5
    and ip,ip,#255
    strb ip,[r4],#1
    cmp ip,#255
    strbeq r0,[r4],#1
    cmp r5,#8
    bhs 1b
2:
.endm
/* r3 table, r10 signed amplitude, r11 magnitude bits, lr symbol */
.macro s21emit
    add ip,r3,lr
    ldrb ip,[ip,#1024]
    add lr,r3,lr,lsl #1
    cmp ip,#0
    beq .Ls21fail
    add lr,lr,#512
    ldrh lr,[lr]
    add ip,ip,r11
    cmp ip,#25
    bhi .Ls21fail
    sub r10,r10,r10,lsr #31
    add r5,r5,ip
    mov r6,r6,lsl ip
    mvn ip,#0
    bic r10,r10,ip,lsl r11
    orr r6,r6,lr,lsl r11
    orr r6,r6,r10
    s21flush
.endm
s21_pack:
    push {r0,r4-r11,lr}
    ldr r7,[sp,#40]
    ldrsh r10,[r1]
    ldr r4,[r0]
    ldr r5,[r0,#12]
    ldr r6,[r0,#8]
    subs r10,r10,r2
    rsbmi lr,r10,#0
    movpl lr,r10
    clz r11,lr
    rsb r11,r11,#32
    cmp r11,#11
    bhi .Ls21fail
    bic r6,r6,#0xff000000
    rsb lr,r5,#24
    mov r6,r6,lsr lr
    mov r0,#0
    mov lr,r11
    s21emit
    /* Drop complete zero suffixes in eight-coefficient groups. */
    add r8,r1,#128
    mov r9,r8
.Ls21last:
    ldmdb r8,{r2,r3,ip,lr}
    orr r2,r2,r3
    orr ip,ip,lr
    orrs r2,r2,ip
    bne .Ls21found
    sub r8,r8,#16
    cmp r8,r1
    bhi .Ls21last
    b .Ls21eob
.Ls21found:
    mov r2,r9
    mov r9,#0
    add r1,r1,#2
    mov r3,r7
.Ls21ac:
    ldrsh r10,[r1],#2
    cmp r10,#0
    addeq r9,r9,#16
    beq .Ls21next
    add lr,r10,#8
    orr ip,lr,r9,lsr #3
    cmp ip,#16
    bhs .Ls21general
    add lr,lr,r9
    ldr lr,[r7,lr,lsl #2]
    mov r9,#0
    ands ip,lr,#31
    beq .Ls21fail
    mov r6,r6,lsl ip
    add r5,r5,ip
    orr r6,r6,lr,lsr #5
    s21flush
.Ls21next:
    cmp r1,r8
    blo .Ls21ac
    cmp r1,r2
    cmpeq r9,#0
    beq .Ls21save
.Ls21eob:
    ldrb ip,[r7,#1024]
    add lr,r7,#512
    cmp ip,#0
    ldrh lr,[lr]
    beq .Ls21fail
    add r5,r5,ip
    orr r6,lr,r6,lsl ip
    s21flush
.Ls21save:
    ldr r1,[sp],#4
    rsb r2,r5,#24
    ldr r3,[r1]
    mov r6,r6,lsl r2
    ldr ip,[r1,#4]
    sub r3,r4,r3
    sub ip,ip,r3
    str r4,[r1]
    str ip,[r1,#4]
    str r6,[r1,#8]
    str r5,[r1,#12]
    mov r0,#1
    pop {r4-r11,pc}
.Ls21general:
    cmp r9,#256
    bhs .Ls21zrl
    cmp r10,#0
    rsbmi lr,r10,#0
    movpl lr,r10
    clz r11,lr
    rsb r11,r11,#32
    cmp r11,#10
    bhi .Ls21fail
    add lr,r9,r11
    mov r9,#0
    s21emit
    b .Ls21next
.Ls21zrl:
    ldrb ip,[r7,#1264]
    add lr,r7,#992
    cmp ip,#0
    ldrh lr,[lr]
    beq .Ls21fail
    add r5,r5,ip
    sub r9,r9,#256
    orr r6,lr,r6,lsl ip
    s21flush
    b .Ls21general
.Ls21fail:
    mov r0,#0
    add sp,sp,#4
    pop {r4-r11,pc}
.size s21_pack,.-s21_pack
.purgem s21flush
.purgem s21emit
