"""IPS and BPS patch build/apply for distributing GBAOS diffs.

IPS: standard PATCH/EOF records (no RLE) so Lunar IPS, Flips, MultiPatch,
and Rom Patcher JS all apply them. BPS: beat/Flips format with source and
target CRC32 so a wrong GBAOS version is rejected.
"""

from __future__ import annotations

import binascii
import struct
from collections.abc import Iterable
from dataclasses import dataclass


class PatchError(Exception):
    pass


@dataclass(frozen=True)
class Span:
    offset: int
    data: bytes


def crc32(data: bytes) -> int:
    return binascii.crc32(data) & 0xFFFFFFFF


def changed_spans(source: bytes, target: bytes, gap: int = 16) -> list[Span]:
    """Contiguous target slices that differ, coalescing holes shorter than gap."""
    if len(source) != len(target):
        raise PatchError(
            f"size mismatch: source {len(source)} vs target {len(target)}"
        )
    raw: list[tuple[int, int]] = []
    i = 0
    n = len(source)
    while i < n:
        if source[i] == target[i]:
            i += 1
            continue
        j = i + 1
        while j < n and source[j] != target[j]:
            j += 1
        raw.append((i, j))
        i = j
    if not raw:
        return []
    merged = [list(raw[0])]
    for start, end in raw[1:]:
        if start - merged[-1][1] <= gap:
            merged[-1][1] = end
        else:
            merged.append([start, end])
    return [Span(s, target[s:e]) for s, e in merged]


# --- IPS -----------------------------------------------------------------

IPS_MAGIC = b"PATCH"
IPS_EOF = b"EOF"
IPS_MAX_RECORD = 0xFFFF
IPS_EOF_OFFSET = 0x454F46


def build_ips(source: bytes, target: bytes) -> bytes:
    out = bytearray(IPS_MAGIC)
    for span in changed_spans(source, target):
        off = span.offset
        data = span.data
        while data:
            chunk = data[:IPS_MAX_RECORD]
            data = data[IPS_MAX_RECORD:]
            if off == IPS_EOF_OFFSET:
                raise PatchError("IPS record offset collides with EOF marker")
            if off > 0xFFFFFF:
                raise PatchError(f"IPS offset {off:#x} exceeds 24-bit")
            out.append((off >> 16) & 0xFF)
            out.append((off >> 8) & 0xFF)
            out.append(off & 0xFF)
            out.append((len(chunk) >> 8) & 0xFF)
            out.append(len(chunk) & 0xFF)
            out.extend(chunk)
            off += len(chunk)
    out.extend(IPS_EOF)
    return bytes(out)


def apply_ips(source: bytes, patch: bytes) -> bytes:
    if not patch.startswith(IPS_MAGIC):
        raise PatchError("not an IPS patch")
    out = bytearray(source)
    i = 5
    n = len(patch)
    while i < n:
        if patch[i : i + 3] == IPS_EOF:
            return bytes(out)
        if i + 5 > n:
            raise PatchError(f"IPS truncated at {i}")
        off = (patch[i] << 16) | (patch[i + 1] << 8) | patch[i + 2]
        length = (patch[i + 3] << 8) | patch[i + 4]
        i += 5
        if length == 0:
            if i + 3 > n:
                raise PatchError("IPS RLE truncated")
            count = (patch[i] << 8) | patch[i + 1]
            val = patch[i + 2]
            i += 3
            _poke(out, off, bytes([val]) * count)
        else:
            if i + length > n:
                raise PatchError("IPS data truncated")
            _poke(out, off, patch[i : i + length])
            i += length
    raise PatchError("IPS missing EOF")


def _poke(out: bytearray, off: int, data: bytes) -> None:
    end = off + len(data)
    if end > len(out):
        out.extend(b"\x00" * (end - len(out)))
    out[off:end] = data


# --- BPS -----------------------------------------------------------------

BPS_MAGIC = b"BPS1"
_SRC_READ = 0
_TGT_READ = 1


def _put_vint(n: int) -> bytes:
    out = bytearray()
    while True:
        x = n & 0x7F
        n >>= 7
        if n == 0:
            out.append(0x80 | x)
            return bytes(out)
        out.append(x)
        n -= 1


def _get_vint(data: bytes, i: int) -> tuple[int, int]:
    value = 0
    shift = 1
    while True:
        if i >= len(data):
            raise PatchError("BPS vint truncated")
        x = data[i]
        i += 1
        value += (x & 0x7F) * shift
        if x & 0x80:
            return value, i
        shift <<= 7
        value += shift


def build_bps(source: bytes, target: bytes, metadata: bytes = b"") -> bytes:
    body = bytearray(BPS_MAGIC)
    body.extend(_put_vint(len(source)))
    body.extend(_put_vint(len(target)))
    body.extend(_put_vint(len(metadata)))
    body.extend(metadata)

    i = 0
    n = len(target)
    src_n = len(source)
    while i < n:
        if i < src_n and source[i] == target[i]:
            j = i + 1
            while j < n and j < src_n and source[j] == target[j]:
                j += 1
            length = j - i
            body.extend(_put_vint(((length - 1) << 2) | _SRC_READ))
            i = j
        else:
            j = i + 1
            while j < n and (j >= src_n or source[j] != target[j]):
                j += 1
            chunk = target[i:j]
            body.extend(_put_vint(((len(chunk) - 1) << 2) | _TGT_READ))
            body.extend(chunk)
            i = j

    body.extend(struct.pack("<I", crc32(source)))
    body.extend(struct.pack("<I", crc32(target)))
    patch = bytes(body) + struct.pack("<I", crc32(body))
    return patch


def apply_bps(source: bytes, patch: bytes) -> bytes:
    if not patch.startswith(BPS_MAGIC):
        raise PatchError("not a BPS patch")
    if len(patch) < 12:
        raise PatchError("BPS too short")
    stored_crc = struct.unpack_from("<I", patch, len(patch) - 4)[0]
    if crc32(patch[:-4]) != stored_crc:
        raise PatchError("BPS patch checksum mismatch")
    src_crc = struct.unpack_from("<I", patch, len(patch) - 12)[0]
    tgt_crc = struct.unpack_from("<I", patch, len(patch) - 8)[0]
    if crc32(source) != src_crc:
        raise PatchError(
            f"BPS source checksum mismatch "
            f"(got {crc32(source):08X}, want {src_crc:08X})"
        )

    i = 4
    src_size, i = _get_vint(patch, i)
    tgt_size, i = _get_vint(patch, i)
    meta_size, i = _get_vint(patch, i)
    i += meta_size
    if src_size != len(source):
        raise PatchError(
            f"BPS source size mismatch ({len(source)} vs {src_size})"
        )

    out = bytearray(tgt_size)
    output_offset = 0
    source_relative = 0
    target_relative = 0
    end = len(patch) - 12
    while i < end:
        cmd, i = _get_vint(patch, i)
        action = cmd & 3
        length = (cmd >> 2) + 1
        if action == _SRC_READ:
            out[output_offset : output_offset + length] = source[
                output_offset : output_offset + length
            ]
            output_offset += length
        elif action == _TGT_READ:
            out[output_offset : output_offset + length] = patch[i : i + length]
            i += length
            output_offset += length
        elif action == 2:
            rel, i = _get_vint(patch, i)
            source_relative += (-1 if rel & 1 else 1) * (rel >> 1)
            out[output_offset : output_offset + length] = source[
                source_relative : source_relative + length
            ]
            source_relative += length
            output_offset += length
        else:
            rel, i = _get_vint(patch, i)
            target_relative += (-1 if rel & 1 else 1) * (rel >> 1)
            for _ in range(length):
                out[output_offset] = out[target_relative]
                output_offset += 1
                target_relative += 1
    if output_offset != tgt_size:
        raise PatchError("BPS did not fill the target")
    result = bytes(out)
    if crc32(result) != tgt_crc:
        raise PatchError("BPS target checksum mismatch")
    return result


def apply_patch(source: bytes, patch: bytes) -> bytes:
    if patch.startswith(BPS_MAGIC):
        return apply_bps(source, patch)
    if patch.startswith(IPS_MAGIC):
        return apply_ips(source, patch)
    raise PatchError("unrecognized patch (need IPS or BPS)")
