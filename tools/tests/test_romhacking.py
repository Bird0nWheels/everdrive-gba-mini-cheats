"""IPS/BPS build and apply, including the real GBAOS pair when present."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from romhacking import (  # noqa: E402
    PatchError,
    apply_bps,
    apply_ips,
    apply_patch,
    build_bps,
    build_ips,
    changed_spans,
    crc32,
)

ROOT = Path(__file__).resolve().parents[2]
STOCK = ROOT / "bak" / "GBASYS" / "GBAOS.gba"
TARGET = ROOT / "GBAOS_cheats_working.gba"


def test_ips_roundtrip_synthetic():
    src = bytes(range(256)) * 4
    dst = bytearray(src)
    dst[10:13] = b"ABC"
    dst[200:208] = b"\x11" * 8
    dst[400] = 0xFF
    patch = build_ips(src, bytes(dst))
    assert patch.startswith(b"PATCH") and patch.endswith(b"EOF")
    assert b"RLE" not in patch  # we never emit a length-0 record
    assert apply_ips(src, patch) == bytes(dst)


def test_bps_roundtrip_synthetic():
    src = b"HELLO WORLD" + bytes(range(64))
    dst = b"HELLO wORLD" + bytes(range(64, 0, -1))
    patch = build_bps(src, dst, metadata=b"test")
    assert patch.startswith(b"BPS1")
    assert apply_bps(src, patch) == dst
    with pytest.raises(PatchError, match="source checksum"):
        apply_bps(src + b"x", patch)


def test_changed_spans_coalesce():
    src = bytearray(32)
    dst = bytearray(32)
    dst[2] = 1
    dst[4] = 2
    dst[20] = 3
    spans = changed_spans(bytes(src), bytes(dst), gap=4)
    assert [s.offset for s in spans] == [2, 20]
    assert spans[0].data == bytes(dst[2:5])


@pytest.mark.skipif(not STOCK.is_file() or not TARGET.is_file(), reason="no local GBAOS")
def test_gbaos_ips_bps_match_working_firmware():
    stock = STOCK.read_bytes()
    target = TARGET.read_bytes()
    ips = build_ips(stock, target)
    bps = build_bps(stock, target, metadata=b"unit")
    assert apply_patch(stock, ips) == target
    assert apply_patch(stock, bps) == target
    assert crc32(apply_bps(stock, bps)) == crc32(target)
    # no RLE, no EOF-offset collision
    assert 0 not in _ips_lengths(ips)
    assert len(ips) < 4096
    assert len(bps) < 4096


def _ips_lengths(patch: bytes) -> list[int]:
    i = 5
    lengths = []
    while patch[i : i + 3] != b"EOF":
        length = (patch[i + 3] << 8) | patch[i + 4]
        lengths.append(length)
        i += 5 + (3 if length == 0 else length)
    return lengths
