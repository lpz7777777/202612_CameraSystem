/* SPDX-License-Identifier: GPL-2.0-or-later
 * The ML linker reserves 10 KiB per input section with relocations.
 * Fold sections only AFTER the JPEG --gc-sections pass. Preserve
 * .rel.text / .rel.rodata, exported entry points and external symbols.
 */
SECTIONS
{
    .text : { *(.text .text.*) }
    .rodata 0 : { *(.rodata .rodata.*) }
    .data : { *(.data .data.*) }
    .bss : { *(.bss .bss.*) *(COMMON) }
}
