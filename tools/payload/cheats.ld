OUTPUT_FORMAT("elf32-littlearm")
OUTPUT_ARCH(arm)
ENTRY(cheats_screen)

SECTIONS
{
    . = 0x0200FC90;
    .payload : {
        LONG(0x54484345);
        *(.text.cheats_screen)
        *(.text.apply_hook)
        *(.text*)
        *(.rodata*)
        *(.data*)
        *(.bss*)
        *(COMMON)
        . = ALIGN(4);
    }
    __payload_end = .;
}
