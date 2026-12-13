#!/usr/bin/env python3
"""Turn cards.yaml into the watch app.

    python tools/build.py                 # encode + verify cards, compile bin/LoyaltyCards.prg
    python tools/build.py --no-compile    # only regenerate app/resources/data/cards.json

Every card is re-encoded, then decoded again and compared byte for byte with cards.yaml;
the build stops if anything differs.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import barcodes  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
CARDS_JSON = APP / "resources" / "data" / "cards.json"
CIQ_HOME = Path.home() / "Library" / "Application Support" / "Garmin" / "ConnectIQ"


def build_cards(yaml_path: Path) -> list[dict]:
    doc = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    cards = doc.get("cards") or []
    out, ids = [], set()
    for card in cards:
        barcodes.validate(card)
        matrix = barcodes.encode(card)
        barcodes.verify(card, matrix)
        cid = barcodes.card_id(card)
        if cid in ids:
            raise barcodes.CardError(f"card {card['name']!r} is a duplicate of another card")
        ids.add(cid)
        _, is2d = barcodes.FORMATS[card["format"]]
        w, h = len(matrix[0]), len(matrix)
        fits = []
        for dev, d in barcodes.SCREENS.items():
            f = barcodes.fit(w, h, is2d, d)
            fits.append(f"{dev}: {f.module}px/module" + ("" if f.ok else " (SMALL - may not scan)"))
        print(f"  ok  {card['name']:<24} {card['format']:<10} {w}x{h}  " + ", ".join(fits))
        out.append({"id": cid, "n": str(card["name"]), "d2": is2d, "w": w, "h": h, "b": barcodes.pack(matrix)})
    return out


def find_sdk_bin() -> Path | None:
    if os.environ.get("CIQ_SDK"):
        return Path(os.environ["CIQ_SDK"]) / "bin"
    cfg = CIQ_HOME / "current-sdk.cfg"
    if cfg.exists():
        return Path(cfg.read_text().strip()) / "bin"
    exe = shutil.which("monkeyc")
    return Path(exe).parent if exe else None


def compile_app(device: str, key: Path) -> int:
    sdk_bin = find_sdk_bin()
    if not sdk_bin or not (sdk_bin / "monkeyc").exists():
        print("Connect IQ SDK not found. Install it with the SDK Manager (see README) or set CIQ_SDK.")
        return 1
    if not key.exists():
        print(f"Developer key {key} missing. Run tools/setup.sh first.")
        return 1
    devices = CIQ_HOME / "Devices"
    if devices.exists() and not (devices / device).exists():
        have = sorted(p.name for p in devices.iterdir() if p.name.startswith("fenix8"))
        print(f"Device '{device}' not downloaded in SDK Manager. Fenix 8 devices you have: {have or 'none'}")
        return 1
    out = ROOT / "bin" / "LoyaltyCards.prg"
    out.parent.mkdir(exist_ok=True)
    cmd = [str(sdk_bin / "monkeyc"), "-f", str(APP / "monkey.jungle"), "-d", device,
           "-o", str(out), "-y", str(key), "-r", "-w"]
    print("$ " + " ".join(cmd))
    rc = subprocess.call(cmd)
    if rc == 0:
        print(f"\nBuilt {out}\nCopy it to GARMIN/APPS/ on the watch (e.g. with OpenMTP).")
    return rc


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yaml", type=Path, default=ROOT / "cards.yaml")
    ap.add_argument("--device", default="fenix847mm")
    ap.add_argument("--key", type=Path, default=ROOT / "developer_key.der")
    ap.add_argument("--no-compile", action="store_true")
    args = ap.parse_args()

    if not args.yaml.exists():
        print(f"{args.yaml} not found. Start it with:  cp cards.example.yaml cards.yaml")
        return 1
    print(f"Cards from {args.yaml}:")
    try:
        cards = build_cards(args.yaml)
    except barcodes.CardError as e:
        print(f"ERROR: {e}")
        return 1
    CARDS_JSON.parent.mkdir(parents=True, exist_ok=True)
    CARDS_JSON.write_text(json.dumps(cards, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {len(cards)} card(s) to {CARDS_JSON.relative_to(ROOT)}")
    if args.no_compile:
        return 0
    return compile_app(args.device, args.key)


if __name__ == "__main__":
    sys.exit(main())
