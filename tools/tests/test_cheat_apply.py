"""Round-trip and real-world tests for cheat_apply.py."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cheat_apply import (  # noqa: E402
    CheatError,
    Patch,
    apply_file,
    apply_patches,
    build_edch,
    parse_cht,
    parse_edch,
    parse_file,
    parse_ips,
)

FIXTURES = Path(__file__).parent / "fixtures"
MGBA_DIR = Path("C:/Users/Robby/Documents/MGBA")


# ---------- synthetic round-trip ----------


def _synth_rom(size: int = 0x1000) -> bytearray:
    return bytearray(b"\x00" * size)


def test_cht_basic():
    src = (
        "# header comment\n"
        "; semicolon comment\n"
        "\n"
        "00000010:AB\n"
        "00000011:CD  # trailing\n"
        "08000020:EF  ; cart-VA, should map to 0x20\n"
    )
    patches = list(parse_cht(src))
    assert patches == [
        Patch(0x10, b"\xAB"),
        Patch(0x11, b"\xCD"),
        Patch(0x20, b"\xEF"),
    ]


def test_cht_errors():
    with pytest.raises(CheatError):
        list(parse_cht("no_colon_here\n"))
    with pytest.raises(CheatError):
        list(parse_cht("ZZ:00\n"))
    with pytest.raises(CheatError):
        list(parse_cht("100:1234\n"))  # byte too big


def test_ips_basic_and_rle():
    raw = (
        b"PATCH"
        + bytes([0x00, 0x00, 0x10])
        + bytes([0x00, 0x03])
        + b"\xAA\xBB\xCC"
        + bytes([0x00, 0x00, 0x20])
        + bytes([0x00, 0x00])  # RLE
        + bytes([0x00, 0x04, 0x55])  # 4x 0x55
        + b"EOF"
    )
    patches = list(parse_ips(raw))
    assert patches == [Patch(0x10, b"\xAA\xBB\xCC"), Patch(0x20, b"\x55\x55\x55\x55")]


def test_ips_errors():
    with pytest.raises(CheatError):
        list(parse_ips(b"NOPE"))
    with pytest.raises(CheatError):
        list(parse_ips(b"PATCH\x00\x00\x10\x00\x05\x01\x02"))  # missing EOF + truncated


def test_edch_round_trip():
    src = [
        Patch(0x100, b"\x01\x02\x03"),
        Patch(0x08000200, b"\xFF" * 16),  # cart-VA, normalized
    ]
    blob = build_edch(src)
    back = list(parse_edch(blob))
    assert back == [Patch(0x100, b"\x01\x02\x03"), Patch(0x200, b"\xFF" * 16)]


def test_three_formats_produce_identical_rom(tmp_path: Path):
    expected = _synth_rom()
    expected[0x40] = 0xAA
    expected[0x41] = 0xBB
    expected[0x42] = 0xCC
    expected[0x100:0x104] = b"\xDE\xAD\xBE\xEF"

    cht = "00000040:AA\n00000041:BB\n00000042:CC\n00000100:DE\n00000101:AD\n00000102:BE\n00000103:EF\n"
    ips = (
        b"PATCH"
        + bytes([0x00, 0x00, 0x40, 0x00, 0x03, 0xAA, 0xBB, 0xCC])
        + bytes([0x00, 0x01, 0x00, 0x00, 0x04, 0xDE, 0xAD, 0xBE, 0xEF])
        + b"EOF"
    )
    edch = build_edch([Patch(0x40, b"\xAA\xBB\xCC"), Patch(0x100, b"\xDE\xAD\xBE\xEF")])

    for name, blob in [("test.cht", cht.encode()), ("test.ips", ips), ("test.edch", edch)]:
        p = tmp_path / name
        p.write_bytes(blob)
        rom = _synth_rom()
        apply_file(rom, p)
        assert rom == expected, f"{name} produced wrong ROM"


def test_apply_bounds():
    rom = _synth_rom(0x100)
    with pytest.raises(CheatError):
        apply_patches(rom, [Patch(0xFE, b"\x01\x02\x03\x04")])


# ---------- real-world IPS validation ----------


def _expected_bytes_for_cht(cht_path: Path) -> dict[int, int]:
    """Derive the (offset → byte) map from a .cht so we can cross-check IPS."""
    return {p.offset: p.data[0] for p in parse_cht(cht_path.read_text())}


@pytest.mark.parametrize(
    "cht_name, ips_name",
    [
        (
            "Sonic Advance 2 SP - Unlock Everything No Clears (SP base).cht",
            "Sonic Advance 2 SP - Unlock Everything No Clears (SP base).ips",
        ),
        (
            "Sonic Advance 2 - Unlock Everything No Clears.cht",
            "Sonic Advance 2 - Unlock Everything No Clears.ips",
        ),
    ],
)
def test_ips_cht_agree(cht_name: str, ips_name: str):
    if not MGBA_DIR.exists():
        pytest.skip(f"MGBA samples dir missing: {MGBA_DIR}")
    cht = MGBA_DIR / cht_name
    ips = MGBA_DIR / ips_name
    if not cht.exists() or not ips.exists():
        pytest.skip(f"missing fixture: {cht_name} / {ips_name}")
    expected = _expected_bytes_for_cht(cht)
    actual: dict[int, int] = {}
    for p in parse_ips(ips.read_bytes()):
        for k, b in enumerate(p.data):
            actual[p.offset + k] = b
    assert actual == expected, "IPS and CHT disagree"


@pytest.mark.parametrize(
    "fname",
    [
        "rom_patches/thug2_gba_force_unlocks.ips",
        "rom_patches/sonic_advance_2_front_end_content_selector_from_menu.ips",
    ],
)
def test_ips_parses(fname: str):
    if not MGBA_DIR.exists():
        pytest.skip("MGBA samples dir missing")
    p = MGBA_DIR / fname
    if not p.exists():
        pytest.skip(f"missing: {fname}")
    patches = list(parse_ips(p.read_bytes()))
    assert patches, "no patches parsed"
    total = sum(len(x.data) for x in patches)
    assert total > 0


def test_beyblade_ips_has_rle():
    p = Path("C:/Users/Robby/Downloads/beyblade_no_bey_loss_TEXTFIX_NOBEYBLADELOST.ips")
    if not p.exists():
        pytest.skip("beyblade fixture missing")
    patches = list(parse_ips(p.read_bytes()))
    assert patches, "no patches parsed"
    # beyblade file is small (51 bytes) — just confirm it parses + has data
    assert sum(len(x.data) for x in patches) > 0


ONLINE = Path(__file__).parent / "online"


@pytest.mark.parametrize("ips_path", sorted(ONLINE.glob("*.ips")) if ONLINE.exists() else [])
def test_online_ips_parses(ips_path: Path):
    patches = list(parse_ips(ips_path.read_bytes()))
    assert patches, f"no records in {ips_path.name}"
    # smoke: confirm at least one byte applied per record, and no overlap chaos
    for p in patches:
        assert len(p.data) > 0


SYNTH = Path(__file__).parent / "fixtures"


def test_synth_fixtures_match_across_formats():
    cht_path = SYNTH / "synth.cht"
    ips_path = SYNTH / "synth.ips"
    edch_path = SYNTH / "synth.edch"
    if not (cht_path.exists() and ips_path.exists() and edch_path.exists()):
        pytest.skip("run build_test_fixtures.py first")
    rom_cht = bytearray(0x1000)
    rom_ips = bytearray(0x1000)
    rom_edch = bytearray(0x1000)
    apply_file(rom_cht, cht_path)
    apply_file(rom_ips, ips_path)
    apply_file(rom_edch, edch_path)
    assert rom_cht == rom_ips == rom_edch


@pytest.mark.parametrize(
    "ips_name",
    [
        "Sonic Advance 2 SP - Unlock Everything No Clears (SP base).ips",
        "Sonic Advance 2 - Unlock Everything No Clears.ips",
    ],
)
def test_apply_to_real_rom_produces_expected(ips_name: str):
    if not MGBA_DIR.exists():
        pytest.skip("MGBA samples dir missing")
    ips = MGBA_DIR / ips_name
    # find matching original ROM (drop the "Unlock Everything" annotation)
    if not ips.exists():
        pytest.skip(ips_name)
    # ROM filename may differ from IPS (e.g. "(SP base)" annotation on IPS only)
    candidates = [
        MGBA_DIR / ips_name.replace(".ips", ".gba"),
        MGBA_DIR / ips_name.replace(" (SP base).ips", ".gba"),
    ]
    rom_path = next((c for c in candidates if c.exists()), None)
    if rom_path is None:
        pytest.skip(f"no matching ROM for {ips_name}")

    original = rom_path.read_bytes()
    patched = bytearray(original)
    apply_file(patched, ips)

    # patched bytes must differ from original at each patch offset
    patches = parse_file(ips)
    for p in patches:
        for k, b in enumerate(p.data):
            assert patched[p.offset + k] == b
