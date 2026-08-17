"""Generate synth.ips + synth.edch that match synth.cht byte-for-byte."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))
from cheat_apply import Patch, build_edch, parse_cht

here = Path(__file__).parent / "tests" / "fixtures"
cht = (here / "synth.cht").read_text()
patches = list(parse_cht(cht))

# IPS — coalesce contiguous bytes per fixture into one record where natural
groups: list[Patch] = []
for p in patches:
    if groups and groups[-1].offset + len(groups[-1].data) == p.offset:
        groups[-1] = Patch(groups[-1].offset, groups[-1].data + p.data)
    else:
        groups.append(p)

ips = bytearray(b"PATCH")
for g in groups:
    if g.offset > 0xFFFFFF:
        raise SystemExit(f"IPS offset overflow: {g.offset:X}")
    ips += bytes([(g.offset >> 16) & 0xFF, (g.offset >> 8) & 0xFF, g.offset & 0xFF])
    ips += bytes([(len(g.data) >> 8) & 0xFF, len(g.data) & 0xFF])
    ips += g.data
ips += b"EOF"
(here / "synth.ips").write_bytes(bytes(ips))

(here / "synth.edch").write_bytes(build_edch(groups))
print(f"wrote synth.ips ({len(ips)} bytes), synth.edch ({(here/'synth.edch').stat().st_size} bytes)")
