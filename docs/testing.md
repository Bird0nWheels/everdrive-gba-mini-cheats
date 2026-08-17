# Hardware test plan

Hardware notes for this tree. Saves were confirmed on the EverDrive GBA mini
before the v1.0 release. Re-run the stock-path items after any firmware change.

The patch only adds a menu item and a write-just-before-reset. Everything
else should still be stock. The failures we care about are: OS freeze on
boot, games that no longer start, saves that do not load or write, and a
cheat that applies to the wrong bytes.

---

## Before you boot

1. Remount the SD on the PC.
2. Confirm `GBASYS/GBAOS.gba` is the patched image (same bytes as
   `GBAOS_cheats_working.gba`), not stock.
3. Keep `bak/GBASYS/GBAOS.gba` so you can restore if the OS will not boot.
4. `CHEATS/` should contain at least:
   - `sonic_sp_unlock.cht` (already proven)
   - `sonic_sp_unlock.ips` (same bytes, other parser)
   - one `.edch` (the synth file is fine for a “does it apply” smoke test;
     it writes a handful of bytes at `0x40` / `0x100` / `0x200`)
5. Eject, insert, power on.

If the OS never reaches the file list, restore stock `GBAOS.gba` and stop.

---

## Stock OS paths (no cheat selected)

These must still work exactly as they did before the patch.

| # | Action | Pass |
| --- | --- | --- |
| 1 | File browser lists games, folders, and can be cancelled | |
| 2 | Highlight a GBA game, open the action menu. **Cheats** is the last item. Start / other stock items are still there and in the same order | |
| 3 | **Start** a game you have played before. It boots. Existing save is present | |
| 4 | Play long enough to save in-game (or trigger SRAM/Flash/EEPROM autosave). Soft-reset or power-cycle, start again, save is still there | |
| 5 | **Hex** (or the stock viewer item) still opens and exits | |
| 6 | **Delete** still prompts and can be cancelled (do not actually delete a ROM you care about) | |
| 7 | Open **Cheats**, then B / cancel. Back in the file list. Start that game with no cheat. Game is unmodified | |
| 8 | Open **Cheats** on a card with an empty / missing `CHEATS/` folder. You get `(no cheats)`, cancel works | |

Do this on more than one game. Suggested spread:

- A game you already know works with the `.cht` (Sonic Advance 2) — **Start**
  without opening Cheats, confirm it is *not* patched.
- A different commercial GBA ROM (another save type if you have one:
  SRAM vs Flash vs EEPROM).
- If you use GB/GBC via `GBASYS/emu`, start one of those too. The cheat hook
  sits on the same game-action menu; it should be inert if you just press Start.

---

## Cheat apply

Only after the stock paths above look clean.

| # | Action | Pass |
| --- | --- | --- |
| 9 | Sonic Advance 2 → Cheats → `sonic_sp_unlock.cht`. Game starts, unlock is present (same as last successful run) | |
| 10 | Power-cycle. Sonic Advance 2 → **Start** (no Cheats). Game is stock again (patches are not written back to the SD ROM) | |
| 11 | Same game → Cheats → `sonic_sp_unlock.ips`. Same unlock as the `.cht` | |
| 12 | Any game → Cheats → `test_synth.edch` (or `synth.edch`). Game still boots. This only pokes a few low ROM bytes; treat it as “EDCH parser + write path lived”, not as a visible cheat | |
| 13 | Pick a file that is not a valid cheat (garbage renamed `.cht`). Menu should show `bad fmt` / `0 patches` / `read fail` and **not** launch | |

IPS/EDCH on a real game is the new code. If 9 works and 11/12 hang or boot
unpatched, the stash/apply path is the suspect — not the menu hook.

---

## What “broken OS” looks like

| Symptom | Likely cause |
| --- | --- |
| Black screen before file list | Boot copy / payload crash. Restore stock. |
| Menu opens, selecting anything freezes | Stub `dispatch` or a bad BL. |
| Start works, Cheats freezes | `cheats_screen` / `list_dir` / `menu_show`. |
| Cheat selected, game never appears | `apply_hook` / `enable_we` / PSRAM write, or `ed_reboot` not reached. |
| Game boots stock after a “successful” cheat | Apply never wrote (WE bits, dry-run only, or `g_flen` cleared). |
| Save missing or new save not kept | Unrelated to cheats in theory — report it; that is a release blocker. |
| Other games freeze only after using Cheats once | FILEBUF / `g_*` state leaking, or CFG shadow left wrong. Power-cycle and try Start on a different ROM. |

---

## After the list is green

Publish **source + docs only** — not `GBAOS.gba`, not IDA databases, not the
experimental `GBAOS_*.gba` leftovers. v1.0 shipped after stock Start still
loaded existing saves.
