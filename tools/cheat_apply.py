"""
EverDrive GBA Cheats - reference parser/applier for 3 formats.

Formats:
  .cht  text "AAAAAAAA:BB" per line, '#' or ';' comments. Address is 32-bit;
        if high byte == 0x08 it's a cart-VA, masked to ROM-file offset.
  .ips  Standard IPS: magic "PATCH", then records [u24 off][u16 len][bytes]
        or RLE [u24 off][u16 0][u16 count][u8 val]. Terminator "EOF".
  .edch Custom binary: magic "EDCH", u8 version=1, u8 reserved, then records
        [u32 off][u16 len][bytes]. Terminator off==0xFFFFFFFF.

Each parser yields (offset, bytes) tuples. apply_patch() writes them into rom.

Reference impl only — used to validate test fixtures and as oracle for the
ARM Thumb port that goes into GBAOS firmware.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator


CART_BASE = 0x08000000
CART_MASK = 0x01FFFFFF


@dataclass
class Patch:
    offset: int
    data: bytes

    def __repr__(self) -> str:
        return f"Patch(0x{self.offset:08X}, {len(self.data)} bytes)"


class CheatError(Exception):
    pass


def _normalize_offset(off: int) -> int:
    if (off & 0xFE000000) == CART_BASE:
        return off & CART_MASK
    return off


def parse_cht(text: str) -> Iterator[Patch]:
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].split(";", 1)[0].strip()
        if not line:
            continue
        if ":" not in line:
            raise CheatError(f"line {lineno}: missing ':'  ({raw!r})")
        addr_s, byte_s = line.split(":", 1)
        addr_s = addr_s.strip()
        byte_s = byte_s.strip()
        try:
            off = int(addr_s, 16)
            val = int(byte_s, 16)
        except ValueError as e:
            raise CheatError(f"line {lineno}: bad hex ({raw!r})") from e
        if not 0 <= val <= 0xFF:
            raise CheatError(f"line {lineno}: byte out of range ({val})")
        yield Patch(_normalize_offset(off), bytes([val]))


def parse_ips(data: bytes) -> Iterator[Patch]:
    if len(data) < 8:
        raise CheatError("IPS too short")
    if data[:5] != b"PATCH":
        raise CheatError("IPS missing PATCH magic")
    i = 5
    n = len(data)
    while i < n:
        if data[i : i + 3] == b"EOF":
            return
        if i + 5 > n:
            raise CheatError(f"IPS truncated at {i}")
        off = (data[i] << 16) | (data[i + 1] << 8) | data[i + 2]
        length = (data[i + 3] << 8) | data[i + 4]
        i += 5
        if length == 0:
            if i + 3 > n:
                raise CheatError(f"IPS RLE header truncated at {i}")
            rle_count = (data[i] << 8) | data[i + 1]
            val = data[i + 2]
            i += 3
            yield Patch(off, bytes([val]) * rle_count)
        else:
            if i + length > n:
                raise CheatError(f"IPS data truncated at {i}")
            yield Patch(off, data[i : i + length])
            i += length
    raise CheatError("IPS missing EOF marker")


EDCH_MAGIC = b"EDCH"
EDCH_VERSION = 1


def parse_edch(data: bytes) -> Iterator[Patch]:
    if len(data) < 6:
        raise CheatError("EDCH too short")
    if data[:4] != EDCH_MAGIC:
        raise CheatError("EDCH missing magic")
    if data[4] != EDCH_VERSION:
        raise CheatError(f"EDCH unsupported version {data[4]}")
    i = 6
    n = len(data)
    while i < n:
        if i + 6 > n:
            raise CheatError(f"EDCH truncated header at {i}")
        off, length = struct.unpack_from("<IH", data, i)
        i += 6
        if off == 0xFFFFFFFF:
            return
        if i + length > n:
            raise CheatError(f"EDCH truncated payload at {i}")
        yield Patch(_normalize_offset(off), data[i : i + length])
        i += length
    raise CheatError("EDCH missing terminator")


def build_edch(patches: Iterable[Patch]) -> bytes:
    out = bytearray(EDCH_MAGIC)
    out += bytes([EDCH_VERSION, 0])
    for p in patches:
        if len(p.data) > 0xFFFF:
            raise CheatError("EDCH record > 64KB; split it")
        out += struct.pack("<IH", _normalize_offset(p.offset), len(p.data))
        out += p.data
    out += struct.pack("<IH", 0xFFFFFFFF, 0)
    return bytes(out)


def parse_file(path: Path) -> list[Patch]:
    suffix = path.suffix.lower()
    raw = path.read_bytes()
    if suffix == ".cht":
        return list(parse_cht(raw.decode("utf-8", errors="replace")))
    if suffix == ".ips":
        return list(parse_ips(raw))
    if suffix == ".edch":
        return list(parse_edch(raw))
    raise CheatError(f"unknown cheat extension: {path.suffix}")


def apply_patches(rom: bytearray, patches: Iterable[Patch]) -> None:
    n = len(rom)
    for p in patches:
        end = p.offset + len(p.data)
        if end > n:
            raise CheatError(
                f"patch {p} runs past ROM size 0x{n:X} (ends at 0x{end:X})"
            )
        rom[p.offset : end] = p.data


def apply_file(rom: bytearray, path: Path) -> int:
    patches = parse_file(path)
    apply_patches(rom, patches)
    return sum(len(p.data) for p in patches)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("rom", type=Path)
    ap.add_argument("cheat", type=Path)
    ap.add_argument("-o", "--out", type=Path, required=True)
    args = ap.parse_args()
    rom = bytearray(args.rom.read_bytes())
    n = apply_file(rom, args.cheat)
    args.out.write_bytes(rom)
    print(f"wrote {args.out} ({n} cheat bytes applied)")
