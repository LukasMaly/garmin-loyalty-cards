# Loyalty Cards / Věrnostní karty

An offline Garmin Connect IQ watch app for the **Fenix 8 47mm** (AMOLED) that shows your loyalty-card barcodes and QR codes.

<p align="center"><img src="docs/demo.gif" width="360" alt="Loyalty Cards on a Fenix 8 47mm (simulator, demo cards)"></p>

- The menu is the watch's own native list, with your most recently used cards first.
- Selecting a card shows only the barcode, sized to fit the round screen at full brightness.
- The app has no permissions and never goes online. Cards are compiled into the app.
- It shows "Věrnostní karty" when the watch language is Czech and "Loyalty Cards" otherwise.

```
screenshots/*.png ──scan_cards.py──▶ cards.yaml ──build.py──▶ bin/LoyaltyCards.prg ──USB──▶ watch
```

## One-time setup

1. **Java**, needed by Garmin's compiler:
   ```bash
   brew install --cask temurin
   ```
2. **Connect IQ SDK.** Install *SDK Manager*, open it and sign in with a free Garmin account. The device files are only available through it.
   ```bash
   brew install --cask connectiq-sdk-manager
   ```
   - On the **SDK** tab, download the latest SDK and click *Use as Active SDK*.
   - On the **Devices** tab, download **fēnix® 8 47mm**.
3. **uv** (or any Python 3.10+; setup uses uv when it finds it) and **OpenMTP**, which is needed to copy files to the watch because Finder can't see it:
   ```bash
   brew install uv
   ```
   ```bash
   brew install --cask openmtp
   ```
4. **Project setup.** This creates `.venv` and your signing key `developer_key.der`. Keep the key: updates to the app must be signed with the same key.
   ```bash
   tools/setup.sh
   ```
   ```bash
   source .venv/bin/activate
   ```

## Adding cards

Your cards live in `cards.yaml`, which git ignores because card numbers work for anyone who has them. On a fresh copy of the repo, start it from the example once and delete the example cards:
```bash
cp cards.example.yaml cards.yaml
```

1. Take screenshots of the cards (from the store's app or a web page) and put them in `screenshots/`.
2. Scan them. New cards are appended to `cards.yaml` and named after the file:
   ```bash
   python tools/scan_cards.py screenshots/*.png
   ```
3. Edit `cards.yaml` to rename, reorder or delete cards. You can also add cards by hand; the fields are explained at the top of the file.
4. Optionally check how each card will look on the watch, and scan the PNGs with your phone:
   ```bash
   python tools/preview.py
   ```
5. Build:
   ```bash
   python tools/build.py
   ```
   Every card is re-encoded, decoded again and compared byte for byte with `cards.yaml`. The build stops if anything differs. It also warns if a code would be too small to scan.
6. Connect the watch over USB, open OpenMTP and copy `bin/LoyaltyCards.prg` into `GARMIN/APPS/`. Disconnect, and the app appears in the watch's app list.

To update the cards later, repeat steps 2–6. Copying the new `.prg` over the old one keeps the last-used order.

## How faithful are the codes?

The scanner stores the exact bytes inside each code and its format. For QR codes it also stores the error-correction level, version (size) and mask. When those match the screenshot, it reports `(identical pattern)` and the watch draws the same pixel pattern. In every case, the build proves that the code on the watch decodes to exactly the same data.

## Testing in the simulator

```bash
python tools/test_roundtrip.py
```
```bash
"$(cat ~/Library/Application\ Support/Garmin/ConnectIQ/current-sdk.cfg)/bin/connectiq" &
```
```bash
"$(cat ~/Library/Application\ Support/Garmin/ConnectIQ/current-sdk.cfg)/bin/monkeydo" bin/LoyaltyCards.prg fenix847mm
```
To check the Czech version, switch the simulator to Czech under *Settings → Language*.

## Layout

- `cards.yaml`: your cards (human-readable, not in git). `cards.example.yaml` shows the format.
- `tools/`: `scan_cards.py`, `build.py`, `preview.py`, `barcodes.py` (shared encoder and fit logic), and tests.
- `app/`: the Monkey C watch app. `app/resources/data/cards.json` is generated (and not in git), so don't edit it.
