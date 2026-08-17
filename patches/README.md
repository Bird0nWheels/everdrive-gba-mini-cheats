# Firmware patches

These turn stock EverDrive GBA mini `GBAOS.gba` into the cheat-enabled OS.
They are ordinary IPS / BPS files — the same formats Flips, Lunar IPS,
MultiPatch, beat, and [Rom Patcher JS](https://www.marcrobledo.com/RomPatcher.js/)
already know.

`GBAOS.gba` itself is not in this repository.

## Files

| Patch | Size | Notes |
| --- | --- | --- |
| [everdrive-gba-mini-cheats-v1.0.0.bps](everdrive-gba-mini-cheats-v1.0.0.bps) | 2302 bytes | Preferred. Source + target CRC32. |
| [everdrive-gba-mini-cheats-v1.0.0.ips](everdrive-gba-mini-cheats-v1.0.0.ips) | 2081 bytes | Standard `PATCH`/`EOF` records, no RLE. |

Both produce the same 128 KiB output.

## Source / target

| | Size | MD5 | CRC32 |
| --- | --- | --- | --- |
| Stock `GBAOS.gba` | 131072 | `5746dd663f8579240928c03edfb9c086` | `78350881` |
| After patch | 131072 | `752f8cad4a5a3abc556d003e0d5cae09` | `3534D530` |

Confirm the stock MD5 before applying IPS. BPS will refuse a different file.

## Apply

**Floating IPS (Flips)** — open Flips, “Apply patch”, pick the `.bps` (or
`.ips`), pick your copy of `GBAOS.gba`, save the result over
`GBASYS/GBAOS.gba` on the card (or next to it, then copy).

**Lunar IPS** — IPS only. “Apply IPS Patch”, select the `.ips`, then the
`GBAOS.gba` copy. Lunar overwrites the file you select; patch a copy.

**Rom Patcher JS** — browser, no install. Choose ROM + patch, download the
output, copy it to `GBASYS/GBAOS.gba`.

Do not apply these to a game ROM. They only make sense against the 128 KiB
OS image.

## Rebuild

If you rebuilt `GBAOS_cheats_working.gba` from source:

```text
python tools/make_os_patches.py
```

That rewrites the two files in this folder and checks a round-trip apply.
