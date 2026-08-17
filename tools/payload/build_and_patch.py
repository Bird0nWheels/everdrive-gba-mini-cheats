"""Compile the cheats payload and patch stock GBAOS.gba."""
from __future__ import annotations

import os
import struct
import subprocess
import sys
from pathlib import Path

PAY = Path(__file__).resolve().parent
ROOT = PAY.parents[1]


def _devkit_bin() -> Path:
    env = os.environ.get("DEVKITARM")
    if env:
        p = Path(env) / "bin"
        if (p / "arm-none-eabi-gcc.exe").exists() or (p / "arm-none-eabi-gcc").exists():
            return p
    win = Path(r"C:\devkitPro\devkitARM\bin")
    if win.exists():
        return win
    return Path("/opt/devkitpro/devkitARM/bin")


def _tool(name: str) -> Path:
    bindir = _devkit_bin()
    exe = bindir / f"{name}.exe"
    if exe.exists():
        return exe
    return bindir / name


def _find_stock() -> Path:
    env = os.environ.get("GBAOS_STOCK")
    if env:
        p = Path(env)
        if p.is_file():
            return p
    for p in (
        ROOT / "bak" / "GBASYS" / "GBAOS.gba",
        ROOT / "GBAOS.gba",
        Path("GBAOS.gba"),
    ):
        if p.is_file():
            return p
    raise SystemExit(
        "stock GBAOS.gba not found. Copy yours to bak/GBASYS/GBAOS.gba "
        "or set GBAOS_STOCK to the file."
    )


def _find_sd() -> Path | None:
    env = os.environ.get("GBAOS_SD")
    if env:
        return Path(env)
    for letter in "DEFGHI":
        p = Path(f"{letter}:/GBASYS/GBAOS.gba")
        if p.parent.is_dir():
            return p
    return None


STOCK = None  # resolved in main()
OUT_LOCAL = ROOT / "GBAOS_cheats_working.gba"
CC = _tool("arm-none-eabi-gcc")
LD = _tool("arm-none-eabi-ld")
OC = _tool("arm-none-eabi-objcopy")
NM = _tool("arm-none-eabi-nm")

PAYLOAD_ROM = 0x0800FC90
PAYLOAD_RAM = 0x0200FC90
STUB = 0x0800E950
MENU_BL = 0x08004F74
CASE_BL = 0x08004F9C
REBOOT_BL = 0x0800309A
COPY_END_LIT = 0x080001BC
COPY_END_VAL = 0x02011000  # heap starts at 0x02026000; this gap is unused
CHEATS_STR_ROM = 0x0800FC88


def run(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit(f"command failed: {cmd}")
    return r.stdout + r.stderr


def _test_bl() -> None:
    got = bl_bytes(0x08004F74, 0x0800E950)
    exp = bytes.fromhex("09f0ecfc")
    if got != exp:
        raise SystemExit(f"BL encoder mismatch: {got.hex()} != {exp.hex()}")


def bl_bytes(src: int, dst: int) -> bytes:
    """Thumb-2 BL encoding, src = address of the BL itself."""
    disp = dst - (src + 4)
    if disp % 2:
        raise ValueError("unaligned BL")
    imm32 = disp
    S = 1 if imm32 < 0 else 0
    imm32 &= 0x01FFFFFE
    I1 = (imm32 >> 23) & 1
    I2 = (imm32 >> 22) & 1
    imm10 = (imm32 >> 12) & 0x3FF
    imm11 = (imm32 >> 1) & 0x7FF
    J1 = S ^ (I1 ^ 1)
    J2 = S ^ (I2 ^ 1)
    hw1 = 0xF000 | (S << 10) | imm10
    hw2 = 0xD000 | (J1 << 13) | (1 << 12) | (J2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)


def thumb_stub() -> bytes:
    """Menu trampoline + dispatch + apply veneer at 0x0800E950.

    Payload is boot-copied into EWRAM at 0x0200FC90. No install step.
    """
    asm = r"""
    .syntax unified
    .thumb
    .cpu arm7tdmi
    .text
    .align 2

    menu_add_item:
        ldr     r1, cheats_str
        str     r1, [r3, #0x24]
        str     r2, [r3, #0x28]
        ldr     r1, delete_str
        bx      lr

    .align 2
    dispatch:
        cmp     r3, #4
        beq     go_case4
        cmp     r3, #5
        beq     go_cheats
        bx      lr
    go_case4:
        ldr     r0, case4_addr
        bx      r0
    go_cheats:
        push    {r4, r5, lr}
        ldr     r3, cheats_fn
        bl      call_r3
        pop     {r4, r5}
        pop     {r1}
        cmp     r0, #0
        beq     1f
        ldr     r3, start_addr
        bx      r3
    1:  bx      r1

    .align 2
    apply_veneer:
        push    {r4, lr}
        adds    r4, r0, #0
        ldr     r3, apply_fn
        bl      call_r3
        adds    r0, r4, #0
        ldr     r3, reboot_addr
        pop     {r4}
        pop     {r1}
        bx      r3

    .align 2
    call_r3:
        bx      r3

    .align 2
    cheats_str:     .word 0x0200FC88
    delete_str:     .word 0x0200F69C
    case4_addr:     .word 0x02004FD5
    start_addr:     .word 0x02004FAD
    cheats_fn:      .word 0x0200FC91          @ filled later
    apply_fn:       .word 0x0200FC93          @ filled later
    reboot_addr:    .word 0x02001511
    """
    sfile = PAY / "stub.S"
    ofile = PAY / "stub.o"
    elf = PAY / "stub.elf"
    binp = PAY / "stub.bin"
    sfile.write_text(asm, encoding="utf-8")
    run([str(CC), "-mthumb", "-mcpu=arm7tdmi", "-c", "-o", str(ofile), str(sfile)])
    run(
        [
            str(LD),
            "-Ttext=0x0800E950",
            "--oformat=elf32-littlearm",
            "-e",
            "menu_add_item",
            "-o",
            str(elf),
            str(ofile),
        ]
    )
    run([str(OC), "-O", "binary", str(elf), str(binp)])
    data = binp.read_bytes()
    # pad to word
    if len(data) % 4:
        data += b"\x00" * (4 - len(data) % 4)
    return data


def compile_payload() -> tuple[bytes, int, int]:
    src = PAY / "cheats.c"
    obj = PAY / "cheats.o"
    elf = PAY / "cheats.elf"
    binp = PAY / "cheats.bin"
    run(
        [
            str(CC),
            "-mthumb",
            "-mcpu=arm7tdmi",
            "-Os",
            "-ffreestanding",
            "-fno-builtin",
            "-fno-zero-initialized-in-bss",
            "-fomit-frame-pointer",
            "-c",
            "-o",
            str(obj),
            str(src),
        ]
    )
    run([str(LD), "-T", str(PAY / "cheats.ld"), "-o", str(elf), str(obj)])
    run([str(OC), "-O", "binary", str(elf), str(binp)])
    blob = binp.read_bytes()
    nm = run([str(NM), str(elf)])
    syms = {}
    for line in nm.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            syms[parts[-1]] = int(parts[0], 16)
    print("payload", len(blob), "bytes")
    print(
        "symbols",
        {
            k: hex(v)
            for k, v in syms.items()
            if k in ("cheats_screen", "apply_hook", "g_npats", "g_pats", "__payload_end")
        },
    )
    cs = syms["cheats_screen"] | 1
    ah = syms["apply_hook"] | 1
    return blob, cs, ah


def patch_rom(stock: bytes, stub: bytes, payload: bytes, cs: int, ah: int) -> bytes:
    rom = bytearray(stock)
    max_pay = COPY_END_VAL - PAYLOAD_RAM
    if len(payload) > max_pay:
        raise SystemExit(f"payload too big: {len(payload)} > {max_pay}")
    if len(stub) > 216:
        raise SystemExit(f"stub too big for pad: {len(stub)}")

    # Expand EWRAM boot copy so 0x0800FC90+ is executable.
    rom[COPY_END_LIT - 0x08000000 : COPY_END_LIT - 0x08000000 + 4] = struct.pack(
        "<I", COPY_END_VAL
    )

    s_off = CHEATS_STR_ROM - 0x08000000
    rom[s_off : s_off + 8] = b"Cheats\0\0"

    p_off = PAYLOAD_ROM - 0x08000000
    rom[p_off : p_off + len(payload)] = payload

    st_off = STUB - 0x08000000
    rom[st_off : st_off + len(stub)] = stub

    # fill stub literals: find the template words and patch
    # we assembled with placeholders 0x02038005 for both fns and 0 words
    # locate within stub
    def patch_word(old: int, new: int, nth: int = 0) -> None:
        needle = struct.pack("<I", old)
        start = st_off
        found = 0
        while True:
            i = rom.find(needle, start, st_off + len(stub))
            if i < 0:
                raise SystemExit(f"literal {old:#x} not found (nth={nth})")
            if found == nth:
                rom[i : i + 4] = struct.pack("<I", new)
                return
            found += 1
            start = i + 4

    patch_word(0x0200FC91, cs, 0)
    patch_word(0x0200FC93, ah, 0)

    # BL hooks
    def put_bl(ea: int, target: int) -> None:
        off = ea - 0x08000000
        rom[off : off + 4] = bl_bytes(ea, target)

    put_bl(MENU_BL, STUB + 0x00)  # menu_add_item
    # find dispatch / apply_veneer offsets from stub symbols via nm of stub.elf
    nm = run([str(NM), str(PAY / "stub.elf")])
    ssym = {}
    for line in nm.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            ssym[parts[-1]] = int(parts[0], 16)
    print("stub symbols", {k: hex(v) for k, v in ssym.items()})
    put_bl(CASE_BL, ssym["dispatch"])
    put_bl(REBOOT_BL, ssym["apply_veneer"])
    return bytes(rom)


def main() -> None:
    _test_bl()
    payload, cs, ah = compile_payload()
    stub = thumb_stub()
    print("stub", len(stub), "bytes")
    # recompile stub after we know words? patch_rom fills literals.
    stock_path = _find_stock()
    print("stock", stock_path)
    stock = stock_path.read_bytes()
    rom = patch_rom(stock, stub, payload, cs, ah)
    OUT_LOCAL.write_bytes(rom)
    print("wrote", OUT_LOCAL, len(rom))
    sd = _find_sd()
    if sd is None:
        print("no SD GBASYS folder found; skipped card copy")
        return
    try:
        sd.write_bytes(rom)
        print("wrote", sd)
    except OSError as e:
        print("SD write failed:", e)


if __name__ == "__main__":
    main()
