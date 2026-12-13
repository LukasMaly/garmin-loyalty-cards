#!/usr/bin/env python3
"""Round-trip tests: fake screenshot -> scan -> encode -> decode must give identical data.

    python tools/test_roundtrip.py
"""
from __future__ import annotations

import base64
import sys
import tempfile
import unittest
from pathlib import Path

import segno
import zxingcpp
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import barcodes  # noqa: E402
import scan_cards  # noqa: E402


def screenshot_of(img: Image.Image, pad: int = 80) -> Image.Image:
    """Put a code on a bigger 'phone screenshot' canvas."""
    canvas = Image.new("RGB", (img.width + 2 * pad, img.height + 3 * pad), (240, 240, 245))
    canvas.paste(img.convert("RGB"), (pad, 2 * pad))
    return canvas


class RoundTrip(unittest.TestCase):
    def scan_image(self, img: Image.Image) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "card.png"
            img.save(p)
            found = scan_cards.scan(p)
        self.assertEqual(len(found), 1)
        return found[0]

    def check(self, card: dict, expect: bytes) -> list[list[int]]:
        self.assertEqual(barcodes.payload(card), expect)
        matrix = barcodes.encode(card)
        barcodes.verify(card, matrix)
        return matrix

    def test_qr_identical_pattern(self):
        for data, ver, ec, mask in [("https://example.com/c/12345", 4, "q", 5),
                                    ("1234567890123", 2, "h", 1),
                                    ("Věrnostní karta Ž", 3, "m", 3)]:
            q = segno.make_qr(data, version=ver, error=ec, mask=mask, boost_error=False,
                              encoding="utf-8" if not data.isascii() else None)
            buf = Path(tempfile.mkdtemp()) / "q.png"
            q.save(buf, scale=7, border=4)
            card = self.scan_image(screenshot_of(Image.open(buf)))
            self.assertEqual(card["format"], "QRCode")
            self.assertEqual(card.get("version"), ver)
            self.assertEqual(card.get("ec_level"), ec.upper())
            matrix = self.check(card, data.encode("utf-8"))
            if data.isascii():  # same encoder settings -> pixel-identical
                self.assertEqual(card.get("mask"), mask)
                self.assertEqual(matrix, [list(r) for r in q.matrix])

    def test_qr_binary(self):
        raw = bytes([0, 1, 2, 250, 251, 255]) + b"loyalty"
        q = segno.make_qr(raw, error="m", boost_error=False)
        buf = Path(tempfile.mkdtemp()) / "q.png"
        q.save(buf, scale=8, border=4)
        card = self.scan_image(screenshot_of(Image.open(buf)))
        self.assertIn("data_base64", card)
        self.assertEqual(base64.b64decode(card["data_base64"]), raw)
        self.check(card, raw)

    def test_linear_and_other_2d(self):
        cases = [(zxingcpp.BarcodeFormat.EAN13, "8590000123455"),
                 (zxingcpp.BarcodeFormat.EAN8, "96385074"),
                 (zxingcpp.BarcodeFormat.UPCA, "012345678905"),
                 (zxingcpp.BarcodeFormat.Code128, "LOYAL-2026-0042"),
                 (zxingcpp.BarcodeFormat.Code39, "CARD123"),
                 (zxingcpp.BarcodeFormat.ITF, "12345678"),
                 (zxingcpp.BarcodeFormat.PDF417, "member 998877"),
                 (zxingcpp.BarcodeFormat.Aztec, "AZTEC-CARD-1"),
                 (zxingcpp.BarcodeFormat.DataMatrix, "DM-55443322")]
        for fmt, data in cases:
            with self.subTest(fmt=str(fmt)):
                if fmt == zxingcpp.BarcodeFormat.EAN8:  # zxing-cpp's EAN-8 writer is broken
                    img = barcodes.render([barcodes.encode_ean8(data)], False, scale=4)
                else:
                    img = _to_pil(barcodes.to_image(zxingcpp.create_barcode(data, fmt), scale=4))
                card = self.scan_image(screenshot_of(img))
                if fmt == zxingcpp.BarcodeFormat.UPCA and card["format"] == "EAN13":
                    # zxing-cpp 3 reports UPC-A as EAN-13 with a leading 0: same bars
                    self.check(card, b"0" + data.encode())
                    upca = barcodes.encode({"name": "u", "format": "UPCA", "data": data})
                    self.assertEqual(barcodes.encode(card), upca)
                    continue
                self.assertEqual(card["format"], barcodes.format_name(fmt))
                self.check(card, data.encode())

    def test_fit_inside_round_screen(self):
        import math
        for d in barcodes.SCREENS.values():
            for n in (21, 25, 41, 57):
                f = barcodes.fit(n, n, True, d)
                diag = (n + 4) * f.module * math.sqrt(2)
                self.assertLessEqual(diag, d)
            for n in (67, 95, 200):
                f = barcodes.fit(n, 1, False, d)
                self.assertLessEqual(math.hypot(n * f.module, f.bar_h), d)

    def test_pack(self):
        m = [[1, 0, 1, 1, 0, 0, 0, 0, 1], [0] * 9]
        self.assertEqual(base64.b64decode(barcodes.pack(m)), bytes([0b10110000, 0b10000000, 0, 0]))


def _to_pil(img) -> Image.Image:
    mv = memoryview(img)
    h, w = mv.shape[:2]
    return Image.frombytes("L", (w, h), mv.tobytes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
