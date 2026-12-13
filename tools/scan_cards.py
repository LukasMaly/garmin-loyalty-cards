#!/usr/bin/env python3
"""Find barcodes / QR codes in screenshots and append them to cards.yaml.

    python tools/scan_cards.py screenshots/*.png            # appends to cards.yaml
    python tools/scan_cards.py shot.png --yaml other.yaml
    python tools/scan_cards.py shot.png --dry-run           # just print what was found

Each new card is named after its image file; rename it in cards.yaml as you like.
Existing cards (same format and data) are skipped. Existing text and comments in the YAML are kept.
"""
from __future__ import annotations

import argparse
import base64
import sys
from pathlib import Path

import yaml
import zxingcpp
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import barcodes  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def qr_details(img: Image.Image, bc: zxingcpp.Barcode, data: bytes, ec: str | None) -> dict:
    """Recover QR version and mask from the screenshot so the watch shows the identical pattern."""
    pts = bc.position
    xs = [pts.top_left.x, pts.top_right.x, pts.bottom_right.x, pts.bottom_left.x]
    ys = [pts.top_left.y, pts.top_right.y, pts.bottom_right.y, pts.bottom_left.y]
    if max(xs[0], xs[3]) - min(xs[0], xs[3]) > 2 or max(ys[0], ys[1]) - min(ys[0], ys[1]) > 2:
        return {}  # rotated - not a plain screenshot, let the encoder choose
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    gray = img.convert("L")
    px = gray.load()
    width = right - left
    # top-left finder pattern: its top edge is a dark run of exactly 7 modules
    y = top + 1
    run = 0
    while left + run < right and px[left + run, y] < 128:
        run += 1
    if run < 7:
        return {}
    modules_est = width / (run / 7)
    version = round((modules_est - 17) / 4)
    if not 1 <= version <= 40:
        return {}
    n = 17 + 4 * version
    m = width / n
    grid = [[1 if px[int(left + (j + 0.5) * m), int(top + (i + 0.5) * m)] < 128 else 0
             for j in range(n)] for i in range(n)]
    out = {"version": version}
    for mask in range(8):
        try:
            q = barcodes.make_qr(data, ec, version, mask)
        except Exception:
            return {}
        if [list(r) for r in q.matrix] == grid:
            out["mask"] = mask
            break
    return out


def scan(path: Path) -> list[dict]:
    img = Image.open(path)
    img.load()
    found = zxingcpp.read_barcodes(img.convert("RGB"))
    cards = []
    for i, bc in enumerate(found):
        fmt = barcodes.format_name(bc.format)
        if fmt is None:
            print(f"  {path.name}: skipping unsupported format {bc.format}", file=sys.stderr)
            continue
        data = bc.bytes
        name = path.stem if len(found) == 1 else f"{path.stem} {i + 1}"
        card = {"name": name, "format": fmt}
        try:
            card["data"] = data.decode("utf-8")
            if card["data"].encode("utf-8") != data:
                raise UnicodeDecodeError("utf-8", data, 0, 1, "roundtrip")
        except UnicodeDecodeError:
            card.pop("data", None)
            card["data_base64"] = base64.b64encode(data).decode("ascii")
        if bc.ec_level and fmt == "QRCode":
            card["ec_level"] = bc.ec_level
        if fmt == "QRCode":
            card.update(qr_details(img, bc, data, bc.ec_level or None))
        cards.append(card)
    return cards


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--yaml", type=Path, default=ROOT / "cards.yaml")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    existing = []
    if args.yaml.exists():
        existing = (yaml.safe_load(args.yaml.read_text(encoding="utf-8")) or {}).get("cards") or []
    seen = {(c.get("format"), barcodes.payload(c)) for c in existing}

    new = []
    for path in args.images:
        found = scan(path)
        if not found:
            print(f"  {path.name}: no barcode found", file=sys.stderr)
        for card in found:
            key = (card["format"], barcodes.payload(card))
            if key in seen:
                print(f"  {path.name}: {card['format']} already in {args.yaml.name}, skipped")
                continue
            # make sure we can reproduce it before saving
            matrix = barcodes.encode(card)
            barcodes.verify(card, matrix)
            seen.add(key)
            new.append(card)
            exact = " (identical pattern)" if "mask" in card else ""
            print(f"  {path.name}: {card['format']} -> {card['name']!r}{exact}")

    if not new:
        print("Nothing new to add.")
        return 0
    text = yaml.safe_dump(new, sort_keys=False, allow_unicode=True, width=1000)
    block = "".join("  " + line + "\n" for line in text.splitlines())
    if args.dry_run:
        print(block)
        return 0
    current = args.yaml.read_text(encoding="utf-8") if args.yaml.exists() else ""
    if not existing:
        # no cards yet: keep any comments, drop an empty `cards:` / `cards: []` line
        current = "".join(l for l in current.splitlines(keepends=True)
                          if not l.strip().startswith("cards:"))
        if current and not current.endswith("\n"):
            current += "\n"
        current += "cards:\n"
    elif not current.endswith("\n"):
        current += "\n"
    args.yaml.write_text(current + block, encoding="utf-8")
    print(f"Added {len(new)} card(s) to {args.yaml}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
