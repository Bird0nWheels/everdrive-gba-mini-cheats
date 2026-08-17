# How the GBAOS cheat patches work

This is a map of the unofficial EverDrive GBA mini OS patch: what is overwritten
in `GBAOS.gba`, where the new code lives at runtime, and how a cheat file
becomes bytes in the game ROM.

The stock image is 128 KiB, internal title `GBA/EDGB`. Addresses below are
cart/ROM (`0x08xxxxxx`) unless a RAM address is named.

---

## Why the OS cannot just “patch the ROM file”

The OS copies the selected game from SD into on-cart PSRAM, then remaps the
cartridge so `0x08000000` is that game and resets the GBA into it.

Consequences:

1. After the game is loaded, **the OS is no longer mapped at `0x08xxxxxx`**.
   Every later call must use the EWRAM copy at `0x02xxxxxx`.
2. Cheats have to be applied **to PSRAM**, after the game is in place and
   immediately before `ed_reboot`.
3. The FAT filesystem is still usable while the menu is up, and is not reliable
   after the launch path has torn the OS mapping down. So the cheat file is
   **read during the menu**, stashed in EWRAM, and **applied at reboot**.

That split (parse now, poke later) is the whole design.

---

## Memory map

```
GBA cart / PSRAM
  0x08000000  stock OS (then the game, after load)
  0x080001BC  boot-copy end literal  (patched 0x0200FC8C → 0x02011000)
  0x08001510  ed_reboot (SoftReset / HardReset)
  0x0800309A  BL to ed_reboot          → apply_veneer
  0x08004F74  game-menu item fill      → menu_add_item
  0x08004F9C  game-menu case 4/default → dispatch
  0x0800E950  unused ~216-byte pad     stub (ROM-resident trampolines)
  0x0800FC88  "Cheats" string
  0x0800FC90  payload image (same bytes as EWRAM copy)

EWRAM (OS is memcpy'd here at boot, then runs from here)
  0x02000000  OS image start
  0x02001510  ed_reboot (runtime)
  0x02003A04  fs_open / other FatFs wrappers
  0x0200E950  stub (copied with the OS)
  0x0200FC88  "Cheats\0"
  0x0200FC90  payload  (cheats_screen, apply_hook, parsers)
  0x02011000  FILEBUF  raw cheat file, up to 64 KiB
  0x02026000  stock heap bump-allocator start (IWRAM ptr 0x03000544)

IWRAM
  0x0300001C  CART_CFG shadow (must keep NROM_RAM + ROM_WE)
  0x03000080  FatFs FIL object the OS wrappers use
```

The gap `0x0200FC8C … 0x02026000` is unused by stock. The patch claims the
bottom of that gap for code + the cheat file and leaves the heap alone.

---

## The five writes into GBAOS.gba

`tools/payload/build_and_patch.py` starts from stock `bak/GBASYS/GBAOS.gba`
and makes only these changes.

### 1. Extend the boot memcpy

Stock reset copies `0x08000000 … 0x0800FC8C` into EWRAM and jumps to
`0x02000000`. The payload sits at `0x0800FC90`, which stock never copied — an
early build that left the payload in ROM tail froze the moment the menu tried
to call it after the game occupied `0x08xxxxxx`.

The copy-end literal at **`0x080001BC`** is changed from `0x0200FC8C` to
**`0x02011000`**. That brings the payload (and a little slack) into EWRAM
before `main`. No extra “install” step.

### 2. `"Cheats"` string at `0x0800FC88`

Eight bytes `Cheats\0\0`. The stub stores this pointer into the menu item
table as item 5.

### 3. C payload at `0x0800FC90`

`cheats.c` is compiled Thumb, freestanding, `-Os`, linked by `cheats.ld` at
VMA **`0x0200FC90`**. First word of the image is magic `ECHT` (`0x54484345`)
so a dump is easy to spot.

Exports:

| Symbol | Thumb addr | Role |
| --- | --- | --- |
| `cheats_screen` | `0x0200FC91` (plus compiler offset) | menu: list / load / validate |
| `apply_hook` | filled from `nm` | reboot: write FILEBUF into PSRAM |

The build script patches the stub’s function-pointer literals with the real
`nm` addresses.

### 4. Thumb stub at `0x0800E950`

A 216-byte unused pad in the stock image. Three tiny Thumb-1 functions, all
using `BX` / `BL call_r3` (no `BLX`, no lo-to-lo `MOV`, no `POP {LR}`).

**`menu_add_item`** — stock was about to write item 5 as empty. The stub
writes `"Cheats"` and a dummy second word, then reloads the original
`"Delete"` pointer into `r1` so the rest of the function is unchanged.

**`dispatch`** — stock compared the selected index and branched to case 4
(delete-ish) at `0x02004FD5`. The stub:

- index 4 → original case 4
- index 5 → `cheats_screen()`
  - return 0 → back to the menu caller (cancel / error)
  - return 1 → `BX 0x02004FAD`, the stock **Start** path (load ROM + save +
    `ed_reboot`)

**`apply_veneer`** — replaces the last `BL ed_reboot`. Saves `r0` (the
quick-boot flag), calls `apply_hook`, restores `r0`, `BX 0x02001511`.

### 5. Three Thumb BL retargets

| Site | Stock target | New target |
| --- | --- | --- |
| `0x08004F74` | next instruction in the item-fill | `menu_add_item` |
| `0x08004F9C` | case-4 compare / branch | `dispatch` |
| `0x0800309A` | `ed_reboot` (`0x08001510`) | `apply_veneer` |

The encoder in `build_and_patch.py` is Thumb-2 `BL` (the OS already uses
`BL.W`). A self-test encodes the known stock `0x08004F74 → 0x0800E950`
displacement as `09f0ecfc`.

---

## Runtime path

```
boot
  memcpy 0x08000000 → 0x02000000  (now through 0x02011000)
  run OS from EWRAM

user highlights a ROM, opens the action menu
  menu_add_item writes "Cheats" as item 5
  user picks Cheats
  dispatch → cheats_screen
      list_dir("CHEATS") via OS wrappers
      menu_show("Cheats", names)
      load_cheat(name)
          try CHEATS/  /CHEATS/  0:CHEATS/  0:/CHEATS/  (bare name)
          fs_open / fs_readto (fallback fs_read, then f_read 512-byte chunks)
          stash raw bytes at 0x02011000
          detect_kind (PATCH / EDCH / extension)
          dry-run parse — must emit ≥ 1 byte
      return 1

dispatch BX start_game
  stock loads the ROM into PSRAM, prepares save type
  last call was BL ed_reboot
    apply_veneer
      apply_hook
          enable_we          (see below)
          live parse #1      write each byte into PSRAM
          live parse #2      same writes again (halfword bus)
      BX ed_reboot           SoftReset or HardReset
  game runs, already patched
```

If the user never opens Cheats, `g_flen` / `g_kind` stay zero and
`apply_hook` is a no-op. Start, delete, hex viewer, and the rest of the
stock menu are untouched.

---

## Writing PSRAM

The GBA cartridge bus is **16-bit**. A byte store to `0x0800xxxx` does not do
what a C `*(u8 *)` looks like it should. `write_byte` therefore:

1. Masks a cart-VA `0x08xxxxxx` down to a 24-bit offset.
2. Rejects anything ≥ `0x02000000` (do not poke EWRAM / IWRAM).
3. Reads the aligned halfword at `PSRAM + (off & ~1)`.
4. Replaces the low or high byte.
5. Writes the halfword back.

`apply_hook` runs the parser **twice** so a pair of consecutive odd/even
writes cannot lose a byte to a torn halfword.

### Unlocking writes (`enable_we`)

EverDrive config lives at `REG_BASE 0x09FC0000`. Writes are ignored until
`REG_KEY` (`0x09FC00B4`) is set to `0xA5`.

```
CART_CFG (IWRAM shadow 0x0300001C) |= CFG_REGS_ON | CFG_NROM_RAM | CFG_ROM_WE
REG_KEY  = 0xA5
REG_CFG  = that value
WAITCNT  = 0x4317
```

`CFG_NROM_RAM` (bit 1) must stay set. Clearing it switches the cart off
PSRAM and the “write” lands in the wrong memory — an early bug. The patch
**ORs** the three bits onto the existing shadow rather than replacing it.

`ed_reboot` itself later clears write-enable as part of the stock reset
sequence. That is fine: the game is already patched.

---

## Filesystem calls

Direct FatFs (`f_open` / `f_read` at the library’s ROM addresses) fails once
the OS is running from EWRAM, because those entry points are `0x08…` and the
cart is no longer the OS. The payload only calls the **EWRAM wrappers**:

| Wrapper | EWRAM Thumb |
| --- | --- |
| `fs_open` | `0x02003A04` |
| `fs_close` | `0x02003A48` |
| `fs_readto` | `0x02003A5C` |
| `fs_read` | `0x02003B0C` |
| `fs_remain` | `0x02003B68` |
| `f_read` | `0x0200C454` (used only as a last-resort chunked read) |
| `list_dir` | `0x02003B8C` |
| `dir_count` / `dir_name` / `dir_isdir` | `0x02003D30` / `0x02003CEC` / `0x02003D0C` |
| `menu_show` | `0x020041A0` |

`list_dir` fills an OS work buffer. Directory **names** from that buffer are
copied into a local `names[16][32]` immediately; later menu drawing reuses
the work buffer and would otherwise trash the strings.

`load_cheat` retries several path prefixes because FatFs on this OS accepts
`CHEATS/`, `/CHEATS/`, `0:CHEATS/`, and `0:/CHEATS/` depending on how the
volume was mounted.

---

## Format parsers

All three parsers share `emit(off, byte)` / `emit_mem`. In dry-run mode
(`g_dry = 1`) they only count; live they call `write_byte`.

### CHT

Line-oriented. `#` and `;` start a comment to end of line. First hex run is
the address, `:` switches to the value, newline commits one byte. Invalid hex
digits are skipped (the firmware parser is lazier than `cheat_apply.py`,
which errors).

### IPS

Requires `PATCH`. Then:

```
off24 | len16 | data[len]          # normal
off24 | 0x0000 | count16 | val8    # RLE
"EOF"                              # stop
```

### EDCH v1

Requires `EDCH` + version byte `1`. Then:

```
off32 le | len16 le | data[len]
off32 == 0xFFFFFFFF               # stop
```

`detect_kind` prefers magic over extension so a misnamed IPS still parses.

A selected file is rejected at menu time if the dry-run returns an error or
emits zero bytes (`bad fmt` / `0 patches` / `open fail` / `read fail`). The
game is not launched in that case.

---

## What this patch deliberately does not touch

- Save-type detection, save load/store, RTC, ROM mask, bank switching.
- The hex viewer, delete confirm, and settings menus.
- `ed_reboot` itself — the veneer calls it after apply.
- The heap. Putting the payload at `0x02038000` (inside heap) was tried; the
  allocator reused that RAM and the cheats vanished.

---

## Dead ends (do not repeat)

| Attempt | Why it failed |
| --- | --- |
| `BL` from EWRAM to a payload left in the ROM tail (`0x0801F808`) | After boot-copy the PC is in EWRAM; the same displacement lands in garbage. After game load `0x08` is the game. |
| Payload only in ROM, call via `0x08` at apply time | Cart is the game. |
| Clear / replace `REG_CFG` instead of OR | Drops `CFG_NROM_RAM`; writes miss PSRAM. |
| `*(u8 *)psram = v` | 16-bit cart bus; need halfword RMW. |
| Direct `f_read` at the stock ROM address | Wrong mapping; use `0x0200C454` / `fs_readto`. |
| Keep filenames in `list_dir`’s work buffer | Menu redraw overwrites them. |
| Store payload or tables in IWRAM `0x03001000` | Launch path wipes IWRAM. |
| Store payload in the heap (`0x02038000`) | Bump allocator reuses it. |
| Flatten large IPS/EDCH records into 192 one-byte slots | Big patches silently truncated. Current code keeps the raw file and re-parses. |

---

## Source map

| File | Role |
| --- | --- |
| `tools/payload/cheats.c` | Menu, I/O, parsers, PSRAM writes |
| `tools/payload/cheats.ld` | Link at `0x0200FC90` |
| `tools/payload/stub.S` | Generated trampoline (also written by the build script) |
| `tools/payload/build_and_patch.py` | Compile, encode BLs, splice into stock OS |
| `tools/cheat_apply.py` | Desktop oracle for the three formats |
| `tools/tests/test_cheat_apply.py` | Parser / apply tests |
| `tools/disasm/` | Stock OS listings used to pick hook sites |
