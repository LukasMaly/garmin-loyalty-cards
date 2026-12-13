#!/usr/bin/env python3
"""Render every card from cards.yaml as it will look on the watch, into preview/*.png.

    python tools/preview.py

Scan the PNGs with your phone to check them before copying the app to the watch.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import barcodes  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def watch_image(matrix: list[list[int]], is2d: bool, d: int) -> Image.Image:
    """Same drawing as app/source/BarcodeView.mc: white round screen, centered code."""
    w, h = len(matrix[0]), len(matrix)
    f = barcodes.fit(w, h, is2d, d)
    img = Image.new("L", (d, d), 0)
    draw = ImageDraw.Draw(img)
    draw.ellipse((0, 0, d - 1, d - 1), fill=255)
    m = f.module
    if is2d:
        x0, y0 = (d - w * m) // 2, (d - h * m) // 2
        for y, row in enumerate(matrix):
            for x, v in enumerate(row):
                if v:
                    draw.rectangle((x0 + x * m, y0 + y * m, x0 + (x + 1) * m - 1, y0 + (y + 1) * m - 1), fill=0)
    else:
        x0, y0 = (d - w * m) // 2, (d - f.bar_h) // 2
        for x, v in enumerate(matrix[0]):
            if v:
                draw.rectangle((x0 + x * m, y0, x0 + (x + 1) * m - 1, y0 + f.bar_h - 1), fill=0)
    return img


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yaml", type=Path, default=ROOT / "cards.yaml")
    ap.add_argument("--device", default=barcodes.DEFAULT_DEVICE, choices=list(barcodes.SCREENS))
    ap.add_argument("--out", type=Path, default=ROOT / "preview")
    args = ap.parse_args()

    try:
        d = barcodes.SCREENS[args.device]
        args.out.mkdir(exist_ok=True)
        for card in barcodes.load_cards(args.yaml):
            matrix, is2d = barcodes.prepare(card)
            safe = re.sub(r"[^\w\-]+", "_", card["name"]).strip("_") or "card"
            path = args.out / f"{safe}.png"
            watch_image(matrix, is2d, d).resize((d * 2, d * 2), Image.NEAREST).save(path)
            print(f"  {path.relative_to(ROOT)}")
    except barcodes.CardError as e:
        print(f"ERROR: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
