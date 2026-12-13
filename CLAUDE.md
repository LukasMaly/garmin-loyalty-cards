# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

An offline Garmin Connect IQ watch app (Fenix 8 47mm AMOLED, device id `fenix847mm`, 454×454) that shows loyalty-card barcodes/QR codes, plus Python tools that build the card data on a Mac. "Loyalty Cards" / "Věrnostní karty" (Czech strings in `app/resources-ces`). The app requests no permissions and never goes online.

## Commands

```bash
tools/setup.sh                                   # one-time: .venv (uv if present) + developer_key.der
.venv/bin/python tools/scan_cards.py screenshots/*.png [--dry-run]   # decode images → append to cards.yaml
.venv/bin/python tools/build.py                  # encode + verify + write cards.json + compile bin/LoyaltyCards.prg
.venv/bin/python tools/build.py --no-compile     # data pipeline only (no Connect IQ SDK needed)
.venv/bin/python tools/preview.py                # watch-like PNGs in preview/
.venv/bin/python tools/test_roundtrip.py         # all tests (unittest)
.venv/bin/python -m unittest tools.test_roundtrip.RoundTrip.test_qr_binary   # single test (run from repo root)
```

Simulator: `connectiq` then `monkeydo bin/LoyaltyCards.prg fenix847mm` (SDK bin dir from `~/Library/Application Support/Garmin/ConnectIQ/current-sdk.cfg`). Deploy: copy the `.prg` to `GARMIN/APPS/` over USB (OpenMTP); the watch renames/removes it after installing.

## Architecture

```
screenshots/ ──scan_cards.py──▶ cards.yaml ──build.py──▶ app/resources/data/cards.json ──monkeyc──▶ bin/LoyaltyCards.prg
```

- **Connect IQ can't read files copied to the watch**, so card data is compiled in as a `jsonData` resource. Adding a card = edit `cards.yaml`, rebuild, re-sideload.
- **The watch never encodes barcodes.** `build.py` encodes on the Mac and ships a precomputed bit matrix per card: `{id, n, d2, w, h, b}` where `b` is base64 of rows packed MSB-first, each row padded to whole bytes. `BarcodeView.mc` decodes it and draws runs of dark modules with `fillRectangle`.
- **Fidelity guarantee:** every card is re-encoded (`tools/barcodes.py`: segno for QR with explicit version/mask/ec and `boost_error=False`; zxing-cpp for other formats; custom `encode_ean8`), rendered, decoded again and byte-compared. `scan_cards.py` recovers QR version and mask from the screenshot so the QR pattern is identical to the original. UPC-A decodes as EAN-13 with a leading `0` in zxing-cpp 3.x; that equivalence is accepted.
- **Display fit is implemented twice and must stay in sync:** `fit()` in `tools/barcodes.py` and `fitLayout()` in `app/source/BarcodeView.mc`. 2D codes: quiet zone 2, largest integer module whose diagonal fits the round screen. 1D codes: quiet zone 10 (falls back to 5), integer module across ~98% of the diameter, bar height bounded by the circle. `build.py` warns when a card fits badly.
- **Card id** = `sha1(format + "\0" + payload)[:10]`, so renaming a card in YAML keeps its last-used history. The menu (`CardMenu.mc`, native `Menu2`) is sorted by last use, stored in `Application.Storage` under `lastUsed`.
- zxing-cpp API differs between 2.x and 3.x; `barcodes.to_image()` is the compat shim.

## Conventions / gotchas

- Real card data must never be committed: `cards.yaml`, `screenshots/`, `app/resources/data/cards.json` and `developer_key.*` are git-ignored. `cards.example.yaml` holds fake cards only. Use made-up cards for anything public (README images, tests).
- `scan_cards.py` appends YAML text instead of re-dumping, to keep comments in `cards.yaml`; keep it that way.
- Backlight: `BarcodeView` sets `Attention.backlight(1.0)` on show and `backlight(true)` on hide. Don't use `backlight(false)`: on AMOLED it turns the screen off. Brightness only returns to the user's setting after the display times out; this is accepted.
- Only `fenix847mm` is in the manifest and `SCREENS`; the SDK rejects devices that aren't downloaded in SDK Manager.
- Commits: repo-local identity is already set; add a `Co-Authored-By` trailer.
