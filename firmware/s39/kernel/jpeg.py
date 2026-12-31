#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Apply exact changes in the temporary IJG 10 image."""
from pathlib import Path
def patch(a,b,n=1):
    global s
    if s.count(a)!=n:raise ValueError((a,s.count(a)))
    s=s.replace(a,b)
# jddctmgr writes the same high-bit marker once per column because
# it computes the OR across the complete DQT. Dispatch once per block.
# The rare unsigned path retains all multiplies and the original rounding.
assert 'ismtbl[i]=high>>15;' in Path('jddctmgr.c').read_text()
p=Path('idct26.S')
s=p.read_text()
patch(""".Lcolumn:
    /* Two aligned vector reads in place of eight scattered coefficients
     * and eight scattered multiplier words. Unsigned 16-bit DQTs that
     * exceed signed halfword range go through the same full-width MUL. */
    ldr r3,[r1,#128]
    ldmia r0,{r5,r7,r9,r11}
    cmp r3,#0
    bne .Lwide""","""    ldr r3,[r1,#128]
    cmp r3,#0
    bne .Lwide
.Lcolumn:
    ldmia r0!,{r5,r7,r9,r11}""")
patch('.Lnext_col:\n    add r0,r0,#16','.Lnext_col:')
# The wide DC-only result skips the butterfly in the same way as S36.
# Keep a distinct loop tail, so no marker has to be re-read in either path.
dc=s[s.index('.Ldc:'):s.index('.Lactive:')].replace('.Ldc:', '.Lwide_dc:').replace('.Lnext_col','.Lwide_next')
ac=s[s.index('.Lcol_ac:'):s.index('.Lnext_col:')].replace('.Lcol_ac:', '.Lwide_ac:')
patch('    beq .Ldc','    beq .Lwide_dc')
patch('    b .Lcol_ac',"""    cmp r3,#0
"""+ac+'    b .Lwide_next\n'+dc+""".Lwide_next:
    add r0,r0,#16
    add r1,r1,#16
    add r2,r2,#4
    sub ip,r2,#48
    cmp ip,sp
    bne .Lwide
    b .Lrows""")
# In both regular and wide paths the AC decision is live in NZCV.
# MUL and ADD without S, memory operations and conditional branches
# preserve it until the short-matrix dispatch.
patch('.if \\bias == 1024\n    cmp r3,#0\n.else','.if \\bias == 1024\n.else')
# Independent butterfly pairs give the two result loads time to retire.
patch('''    mul r8,r0,r6
    mla r8,r1,r10,r8
    mul r6,r1,r6
    mla r6,lr,r10,r6''','''    mul r8,r0,r6
    mul r6,r1,r6
    mla r8,r1,r10,r8
    mla r6,lr,r10,r6''')
# The exceptional tail is beyond ADR's single-immediate reach.
patch('.macro calc bias, small=0, preshift=0','.macro calc bias, small=0, preshift=0, wide=0')
patch('.Lwide_ac:\n    stmia sp,{r0,r1}\n    calc 1024','.Lwide_ac:\n    stmia sp,{r0,r1}\n    calc 1024,0,0,1')
for label in ['matrix','shortmatrix']:
    line='    adr r3,.L'+label+r'\preshift'
    patch(line,r'.if \wide'+'\n'+line.replace('adr ','adrl ')+'\n.else\n'+line+'\n.endif')
p.write_text(s)
