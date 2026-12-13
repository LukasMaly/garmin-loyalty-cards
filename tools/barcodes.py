"""Shared barcode helpers: card payloads, encoding to a module matrix, verification and display fitting.

A "matrix" is a list of rows, each row a list of 0/1 ints (1 = dark module), with no quiet zone.
For linear (1D) formats the matrix has exactly one row.
"""
from __future__ import annotations

import base64
import hashlib
import math
from dataclasses import dataclass

from pathlib import Path

import segno
import yaml
import zxingcpp
from PIL import Image, ImageOps

# YAML format name -> (zxing format, is 2D)
FORMATS: dict[str, tuple[zxingcpp.BarcodeFormat, bool]] = {
    "QRCode": (zxingcpp.BarcodeFormat.QRCode, True),
    "Aztec": (zxingcpp.BarcodeFormat.Aztec, True),
    "DataMatrix": (zxingcpp.BarcodeFormat.DataMatrix, True),
    "PDF417": (zxingcpp.BarcodeFormat.PDF417, True),
    "EAN13": (zxingcpp.BarcodeFormat.EAN13, False),
    "EAN8": (zxingcpp.BarcodeFormat.EAN8, False),
    "UPCA": (zxingcpp.BarcodeFormat.UPCA, False),
    "UPCE": (zxingcpp.BarcodeFormat.UPCE, False),
    "Code128": (zxingcpp.BarcodeFormat.Code128, False),
    "Code39": (zxingcpp.BarcodeFormat.Code39, False),
    "Code93": (zxingcpp.BarcodeFormat.Code93, False),
    "ITF": (zxingcpp.BarcodeFormat.ITF, False),
    "Codabar": (zxingcpp.BarcodeFormat.Codabar, False),
}

_NAMES = {f: name for name, (f, _) in FORMATS.items()}

# Watch screen diameter (px): Fenix 8 47mm AMOLED.
SCREENS = {"fenix847mm": 454}
DEFAULT_DEVICE = "fenix847mm"


class CardError(Exception):
    pass


def format_name(fmt: zxingcpp.BarcodeFormat) -> str | None:
    return _NAMES.get(fmt)


def load_cards(path: Path) -> list[dict]:
    """The `cards:` list of a cards.yaml (empty if the file has none)."""
    if not path.exists():
        raise CardError(f"{path} not found. Start it with:  cp cards.example.yaml cards.yaml")
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("cards") or []


def payload(card: dict) -> bytes:
    """Exact bytes the barcode must carry."""
    has_text = "data" in card
    has_b64 = "data_base64" in card
    if has_text == has_b64:
        raise CardError(f"card {card.get('name')!r}: give exactly one of 'data' or 'data_base64'")
    if has_text:
        return str(card["data"]).encode("utf-8")
    return base64.b64decode(card["data_base64"], validate=True)


def card_id(card: dict) -> str:
    """Stable id from content, so renaming a card keeps its last-use history on the watch."""
    h = hashlib.sha1(card["format"].encode() + b"\0" + payload(card)).hexdigest()
    return h[:10]


def validate(card: dict) -> None:
    if not isinstance(card, dict):
        raise CardError(f"each card must be a mapping, got {card!r}")
    if not card.get("name"):
        raise CardError(f"card without a name: {card!r}")
    if card.get("format") not in FORMATS:
        raise CardError(f"card {card['name']!r}: unknown format {card.get('format')!r}; "
                        f"use one of {', '.join(FORMATS)}")
    payload(card)


# ---------------------------------------------------------------- encoding

def make_qr(data: bytes, ec: str | None, version: int | None, mask: int | None) -> segno.QRCode:
    # ASCII as text lets segno use numeric/alphanumeric modes like most encoders; anything else
    # goes in byte mode exactly as given.
    content = data.decode("ascii") if data.isascii() else data
    return segno.make_qr(content, error=(ec or "M").lower(), version=version, mask=mask, boost_error=False)


def qr_matrix(q: segno.QRCode) -> list[list[int]]:
    return [[1 if v else 0 for v in row] for row in q.matrix]


def encode(card: dict) -> list[list[int]]:
    data = payload(card)
    fmt, is2d = FORMATS[card["format"]]
    if card["format"] == "QRCode":
        version, mask = card.get("version"), card.get("mask")
        try:
            q = make_qr(data, card.get("ec_level"), version, mask)
        except segno.DataOverflowError:
            raise CardError(f"card {card['name']!r}: data does not fit QR version {version}")
        return qr_matrix(q)

    try:
        content = data.decode("utf-8")
    except UnicodeDecodeError:
        content = data
    kw = {"ec_level": str(card["ec_level"])} if card.get("ec_level") is not None else {}
    try:
        bc = zxingcpp.create_barcode(content, fmt, **kw)
    except Exception:
        if not kw:
            raise
        bc = zxingcpp.create_barcode(content, fmt)
    mv = memoryview(bc.to_image(scale=1, add_quiet_zones=False))
    h, w = mv.shape
    raw = mv.tobytes()
    ys = range(h) if is2d else [h // 2]  # linear codes: one row is enough
    return [[1 if raw[y * w + x] < 128 else 0 for x in range(w)] for y in ys]


def render(matrix: list[list[int]], is2d: bool, scale: int = 6, quiet: int = 10, bar_height: int = 60) -> Image.Image:
    w, h = len(matrix[0]), len(matrix)
    img = Image.new("L", (w, h))
    img.putdata([0 if v else 255 for row in matrix for v in row])
    img = img.resize((w * scale, (h if is2d else bar_height) * scale), Image.NEAREST)
    return ImageOps.expand(img, border=quiet * scale, fill=255)


def prepare(card: dict) -> tuple[list[list[int]], bool]:
    """Validate, encode and verify a card; returns its module matrix and whether it is 2D."""
    validate(card)
    matrix = encode(card)
    verify(card, matrix)
    return matrix, FORMATS[card["format"]][1]


def verify(card: dict, matrix: list[list[int]]) -> None:
    """Decode our own rendering and require identical format and bytes."""
    fmt, is2d = FORMATS[card["format"]]
    img = render(matrix, is2d, scale=4 if is2d else 3)
    found = zxingcpp.read_barcodes(img, formats=fmt)
    if not found:
        raise CardError(f"card {card['name']!r}: generated {card['format']} could not be decoded")
    want = payload(card)
    got = found[0].bytes
    if card["format"] == "UPCA" and got == b"0" + want:
        got = want  # zxing-cpp 3 reports UPC-A as its EAN-13 form (leading 0, identical bars)
    if got != want:
        raise CardError(f"card {card['name']!r}: generated code decodes to {got!r}, expected {want!r}")


# ---------------------------------------------------------------- display fit
# build.py stores the result in cards.json; the watch draws with it as given.

@dataclass
class Fit:
    module: int   # px per module
    bar_h: int    # px bar height for 1D (0 for 2D)
    ok: bool      # module size big enough to scan reliably


def fit(w: int, h: int, is2d: bool, diameter: int) -> Fit:
    if is2d:
        q = 2  # quiet zone in modules (rest of the round screen is white as well)
        m = int(diameter / math.sqrt((w + 2 * q) ** 2 + (h + 2 * q) ** 2))
        m = max(m, 1)
        return Fit(m, 0, m >= 3)
    for q in (10, 5):
        m = int(diameter * 0.98) // (w + 2 * q)
        while m >= 1:
            width = w * m
            bar_h = min(int(math.sqrt(diameter * diameter - width * width) * 0.85), diameter // 2)
            if bar_h >= diameter // 4:
                return Fit(m, bar_h, m >= 2)
            m -= 1
    width = min(w, diameter)
    bar_h = max(int(math.sqrt(diameter * diameter - width * width) * 0.85), 1)
    return Fit(1, bar_h, False)


# ---------------------------------------------------------------- packing for the watch

def pack(matrix: list[list[int]]) -> str:
    """Rows MSB-first, each padded to whole bytes, concatenated, base64."""
    out = bytearray()
    for row in matrix:
        for i in range(0, len(row), 8):
            byte = 0
            for j in range(8):
                byte <<= 1
                if i + j < len(row) and row[i + j]:
                    byte |= 1
            out.append(byte)
    return base64.b64encode(bytes(out)).decode("ascii")
