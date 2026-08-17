# EverDrive GBA Mini cheat support

Unofficial firmware patch that adds a **Cheats** item to the EverDrive GBA mini
OS game menu. Pick a `.cht`, `.ips`, or `.edch` file from `CHEATS/` on the SD
card; the patch is written into the game already loaded in PSRAM, then the
original launch path (saves included) continues.

This is a patch against stock `GBAOS.gba`. The official OS is not redistributed
here. Build locally against a copy from your own card.

**Status:** v1.0 on hardware. Cheats apply from `CHEATS/`; stock Start still
loads the original save. IPS and EDCH share the same apply path.

---

## What you get

On a highlighted game, the action menu becomes:

| Index | Item |
| --- | --- |
| 0 | Start |
| 1 | (stock item) |
| 2 | (stock item) |
| 3 | (stock item) |
| 4 | (stock item, usually delete / related) |
| 5 | **Cheats** *(new)* |

Select **Cheats**, pick a file, then the OS starts the game as usual. Cancel
returns to the file browser. No cheat selected means a normal stock launch.

---

## Install

1. Back up `GBASYS/GBAOS.gba` from the SD card.
2. Build (see below) or copy a known-good `GBAOS_cheats_working.gba` over
   `GBASYS/GBAOS.gba`.
3. Create `CHEATS/` in the SD root.
4. Put cheat files in `CHEATS/` (max 16 listed; first 16 matching names).
5. Eject the card, boot the EverDrive, open a game, choose **Cheats**.

Stock OS lives at `bak/GBASYS/GBAOS.gba` in this tree (MD5
`5746dd663f8579240928c03edfb9c086`). Restore that file if you want to go back.

---

## Cheat formats

Files are detected first by magic, then by extension.

### `.cht` — one byte per line

```
# comments and ; comments are ignored
0007187C:01
0807187D:02
```

- `ADDRESS:BYTE`, both hex.
- Address may be a ROM-file offset or a cart virtual address (`0x08xxxxxx`).
  Cart VAs are masked to a 24-bit file offset.
- One byte per line.

### `.ips` — standard IPS

`PATCH` + records + `EOF`.

- Record: 24-bit offset, 16-bit length, then that many data bytes.
- Length `0` is RLE: 16-bit count + one fill byte.

Offsets are 24-bit file offsets (IPS has no `0x08` cart-VA form).

### `.edch` — EverDrive cheat binary v1

Little-endian custom format, same payload as the other two:

| Offset | Size | Meaning |
| --- | --- | --- |
| 0 | 4 | `"EDCH"` |
| 4 | 1 | version `1` |
| 5 | 1 | reserved |
| 6… | 4+2+N | records: `u32` offset, `u16` length, `N` bytes |
| end | 4+2 | terminator `offset == 0xFFFFFFFF` |

Offsets may be file offsets or `0x08xxxxxx` cart VAs.

### Limits

- Cheat file is stashed in EWRAM at `0x02011000`, max **64 KiB**.
- Menu lists at most **16** files (`*.cht` / `*.ips` / `*.edch`).
- `.xdelta` is not supported.

A desktop reference parser (and a way to apply a cheat to a ROM file) is
`tools/cheat_apply.py`. Synthetic fixtures that produce the same bytes in all
three formats live in `tools/tests/fixtures/`.

---

## Build

Needs [devkitARM](https://devkitpro.org/) (`arm-none-eabi-gcc` / `ld` / `objcopy`
/ `nm`) and Python 3.

```text
python tools/payload/build_and_patch.py
```

Writes `GBAOS_cheats_working.gba` in the repo root. If a drive has
`GBASYS/GBAOS.gba`, the script copies there too.

Put stock `GBAOS.gba` at `bak/GBASYS/GBAOS.gba`, or set `GBAOS_STOCK`. Optional
`GBAOS_SD` overrides the card path. `DEVKITARM` is used if set.

---

## Docs

| File | Contents |
| --- | --- |
| [docs/how-the-patches-work.md](docs/how-the-patches-work.md) | Firmware hooks, memory map, apply path, why each patch exists |
| [docs/testing.md](docs/testing.md) | Hardware checklist before any public release |

---

## Not official

EverDrive, GBA mini, and GBAOS are Krikzz / krikzz.com. This tree is an
independent reverse-engineered patch. Do not ship stock or patched `GBAOS.gba`
in a public repo; both contain the official OS.
