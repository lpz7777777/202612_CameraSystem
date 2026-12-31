/* SPDX-License-Identifier: GPL-2.0-or-later
 * s38_store(const uint8_t *src, uint32_t *dest, const uint32_t *end,
 *           uint32_t *accum, const uint32_t *light)
 * 8-pixel groups. Input signed UYVY. Output exact R|G<<8|B<<16|Y709<<24.
 * The immutable conversion table has 768 clipping bytes, 2x256 pairs of
 * (biased channel index, green contribution in Q16) immediately after.
 * A group contributes to one original, unsaturated S36 highlight sum.
 */
.syntax unified
.arm
.text
.align 2
.global s38_store
.type s38_store,%function
s38_store:
    push {r2-r11,lr}
    ldr r2,=s38_lanes
    ldr r5,=109 | (366<<16)
.macro pixel off
    ldrb    r9,[r0,#\off]
    ldrb    r10,[r8,r9]
    ldrb    r11,[r7,r9]
    ldrb    ip,[r6,r9]
    smulbb  lr,r10,r5
    orr     r9,r10,r11,lsl #8
    smlabt  lr,r11,r5,lr
    orr     r9,r9,ip,lsl #16
    smlabb  lr,ip,r4,lr
    cmp     r10,#185
    add     lr,lr,#256
    cmplo   r11,#185
    mov     lr,lr,lsr #9
    cmplo   ip,#185
    orr     r9,r9,lr,lsl #24
    str     r9,[r1],#4
    blo     1f
    ldr     r9,[sp,#44]
    cmp     r10,r11
    movlo   r10,r11
    cmp     r10,ip
    movlo   r10,ip
    ldr     r10,[r9,r10,lsl #2]
    ldr     ip,[r9,lr,lsl #2]
    mov     r9,#2048
    smlabt  ip,r10,ip,r9
    add     r3,r3,ip,lsr #12
1:
.endm
.Lgroup:
    ldr     r3,[sp,#4]
    ldr     r3,[r3]
.rept 4
    ldrb    r9,[r0],#4
    ldrb    r10,[r0,#-2]
    add     r4,r2,#768
    add     r9,r4,r9,lsl #3
    add     r4,r4,#2048
    add     r10,r4,r10,lsl #3
    ldmia   r9,{r6,r7}
    ldmia   r10,{r8,r9}
    add     r7,r7,r9
    add     r6,r2,r6
    add     r8,r2,r8
    add     r7,r2,r7,lsr #16
    mov     r4,#37
    pixel -3
    pixel -1
.endr
.purgem pixel
    ldmia   sp,{r9,r10}
    cmp     r1,r9
    str     r3,[r10],#4
    str     r10,[sp,#4]
    blo     .Lgroup
    pop     {r2-r11,pc}
.size s38_store,.-s38_store
.ltorg
/* Read-only data; no mutable state, explicit setup or dynamic allocation. */
.section .rodata
.align 2
.type s38_lanes,%object
s38_lanes:
    .fill 256,1,0
    .set V,0
    .rept 256
        .byte V
        .set V,V+1
    .endr
    .fill 256,1,255
    /* Bias the green channel by 256 before the shift. Signed division
     * of a negative contribution via logical shifts would be wrong. */
    .set V,0
    .rept 256
        .set U,((V^128)-128)
        .word (256*65536+116130*U+32768)>>16,256*65536+32768-22553*U
        .set V,V+1
    .endr
    .set V,0
    .rept 256
        .set R,((V^128)-128)
        .word (256*65536+91881*R+32768)>>16,-46802*R
        .set V,V+1
    .endr
.size s38_lanes,.-s38_lanes
.section .note.GNU-stack,"",%progbits
