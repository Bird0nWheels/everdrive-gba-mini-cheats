"""Build IPS/BPS firmware patches from stock GBAOS.gba → cheat-enabled OS."""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

from romhacking import apply_patch, build_bps, build_ips, changed_spans, crc32

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STOCK = ROOT / "bak" / "GBASYS" / "GBAOS.gba"
DEFAULT_TARGET = ROOT / "GBAOS_cheats_working.gba"
DEFAULT_OUT = ROOT / "patches"
VERSION = "v1.0.0"
BASENAME = f"everdrive-gba-mini-cheats-{VERSION}"


def md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock", type=Path, default=DEFAULT_STOCK)
    ap.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    stock = args.stock.read_bytes()
    target = args.target.read_bytes()
    spans = changed_spans(stock, target)
    changed = sum(len(s.data) for s in spans)
    print(f"stock  {len(stock)}  md5 {md5(stock)}  crc32 {crc32(stock):08X}")
    print(f"target {len(target)}  md5 {md5(target)}  crc32 {crc32(target):08X}")
    print(f"{len(spans)} IPS records, {changed} bytes of payload")

    args.out.mkdir(parents=True, exist_ok=True)
    ips_path = args.out / f"{BASENAME}.ips"
    bps_path = args.out / f"{BASENAME}.bps"
    meta = b"EverDrive GBA mini cheat support " + VERSION.encode("ascii")
    ips = build_ips(stock, target)
    bps = build_bps(stock, target, metadata=meta)
    ips_path.write_bytes(ips)
    bps_path.write_bytes(bps)

    if apply_patch(stock, ips) != target:
        raise SystemExit("IPS round-trip failed")
    if apply_patch(stock, bps) != target:
        raise SystemExit("BPS round-trip failed")
    print(f"wrote {ips_path} ({len(ips)} bytes)")
    print(f"wrote {bps_path} ({len(bps)} bytes)")
    print("round-trip ok")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(e, file=sys.stderr)
        raise SystemExit(1)
