"""Shared barcode helpers: card payloads, encoding to a module matrix, verification and display fitting.

A "matrix" is a list of rows, each row a list of 0/1 ints (1 = dark module), with no quiet zone.
For linear (1D) formats the matrix has exactly one row.
"""
from __future__ import annotations

import base64
import hashlib
import math
from dataclasses import dataclass

import segno
import zxingcpp
from PIL import Image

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

# Watch screen diameter (px): Fenix 8 47mm AMOLED.
SCREENS = {"fenix847mm": 454}


class CardError(Exception):
    pass


def to_image(bc: zxingcpp.Barcode, scale: int = 1, quiet: bool = True):
    """Barcode.to_image across zxing-cpp 2.x (size_hint/with_quiet_zones) and 3.x (scale/add_quiet_zones)."""
    try:
        return bc.to_image(scale=scale, add_quiet_zones=quiet)
    except TypeError:
        img = bc.to_image(with_quiet_zones=quiet)
        if scale == 1:
            return img
        w = memoryview(img).shape[1]
        return bc.to_image(size_hint=w * scale, with_quiet_zones=quiet)


def format_name(fmt: zxingcpp.BarcodeFormat) -> str | None:
    for name, (f, _) in FORMATS.items():
        if f == fmt:
            return name
    return None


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
    try:
        text = data.decode("ascii")
        content, encoding = text, None  # lets segno use numeric/alphanumeric modes like most encoders
    except UnicodeDecodeError:
        content, encoding = data, None  # raw bytes, byte mode, no re-encoding
    return segno.make_qr(content, error=(ec or "M").lower(), version=version, mask=mask,
                         encoding=encoding, boost_error=False)


_EAN_L = ["0001101", "0011001", "0010011", "0111101", "0100011",
          "0110001", "0101111", "0111011", "0110111", "0001011"]


def encode_ean8(digits: str) -> list[int]:
    """EAN-8 modules (zxing-cpp 2.3's EAN-8 writer emits a UPC-A instead)."""
    if len(digits) != 8 or not digits.isdigit():
        raise CardError(f"EAN8 needs 8 digits including the check digit, got {digits!r}")
    check = (10 - sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(digits[:7])) % 10) % 10
    if int(digits[7]) != check:
        raise CardError(f"EAN8 {digits}: wrong check digit, expected {check}")
    right = lambda d: "".join("1" if b == "0" else "0" for b in _EAN_L[int(d)])  # noqa: E731
    bits = "101" + "".join(_EAN_L[int(d)] for d in digits[:4]) + "01010" + \
           "".join(right(d) for d in digits[4:]) + "101"
    return [int(b) for b in bits]


def encode(card: dict) -> list[list[int]]:
    data = payload(card)
    fmt, is2d = FORMATS[card["format"]]
    if card["format"] == "EAN8":
        return [encode_ean8(data.decode("ascii", "replace"))]
    if card["format"] == "QRCode":
        version, mask = card.get("version"), card.get("mask")
        try:
            q = make_qr(data, card.get("ec_level"), version, mask)
        except segno.DataOverflowError:
            raise CardError(f"card {card['name']!r}: data does not fit QR version {version}")
        return [[1 if v else 0 for v in row] for row in q.matrix]

    try:
        content = data.decode("utf-8")
    except UnicodeDecodeError:
        content = data
    ec = str(card["ec_level"]) if card.get("ec_level") is not None else ""
    try:
        bc = zxingcpp.create_barcode(content, fmt, ec_level=ec) if ec else zxingcpp.create_barcode(content, fmt)
    except Exception:
        if not ec:
            raise
        bc = zxingcpp.create_barcode(content, fmt)
    mv = memoryview(to_image(bc, scale=1, quiet=False))
    h, w = mv.shape
    raw = mv.tobytes()
    rows = [[1 if raw[y * w + x] < 128 else 0 for x in range(w)] for y in range(h)]
    if not is2d:
        rows = [rows[h // 2]]
    return rows


def render(matrix: list[list[int]], is2d: bool, scale: int = 6, quiet: int = 10, bar_height: int = 60) -> Image.Image:
    w = len(matrix[0])
    rows = matrix if is2d else [matrix[0]] * bar_height
    h = len(rows)
    img = Image.new("L", ((w + 2 * quiet) * scale, (h + 2 * quiet) * scale), 255)
    px = img.load()
    for y, row in enumerate(rows):
        for x, v in enumerate(row):
            if v:
                for dy in range(scale):
                    for dx in range(scale):
                        px[(x + quiet) * scale + dx, (y + quiet) * scale + dy] = 0
    return img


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
# Must stay identical to fitLayout() in app/source/BarcodeView.mc.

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
    bar_h = max(int(math.sqrt(max(diameter * diameter - width * width, 0)) * 0.85), 1)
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
