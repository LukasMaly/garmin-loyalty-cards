import Toybox.Attention;
import Toybox.Graphics;
import Toybox.Lang;
import Toybox.StringUtil;
import Toybox.WatchUi;

// Full-screen barcode, nothing else. Everything is precomputed by tools/build.py: the module
// matrix (rows packed MSB-first, each row padded to whole bytes, base64), the module size in
// px and, for 1D codes, the bar height that fit the round screen.
class BarcodeView extends WatchUi.View {

    private var _bits as ByteArray;
    private var _w as Number;
    private var _h as Number;
    private var _is2d as Boolean;
    private var _m as Number;
    private var _barH as Number;

    function initialize(card as Dictionary) {
        View.initialize();
        _w = card["w"] as Number;
        _h = card["h"] as Number;
        _is2d = card["d2"] as Boolean;
        _m = card["m"] as Number;
        _barH = card["bh"] as Number;
        _bits = StringUtil.convertEncodedString(card["b"] as String, {
            :fromRepresentation => StringUtil.REPRESENTATION_STRING_BASE64,
            :toRepresentation => StringUtil.REPRESENTATION_BYTE_ARRAY
        }) as ByteArray;
    }

    function onShow() as Void {
        // Full brightness helps scanners read the screen.
        if (Attention has :backlight) {
            try {
                Attention.backlight(1.0);
            } catch (e) {
                try {
                    Attention.backlight(true);
                } catch (e2) {
                }
            }
        }
    }

    // Leaving the barcode (Back, or the app closing): drop the forced full brightness.
    // Connect IQ can't read the user's brightness setting. backlight(false) switches an
    // AMOLED display off, so ask for a plain "screen on" without a brightness level.
    function onHide() as Void {
        if (Attention has :backlight) {
            try {
                Attention.backlight(true);
            } catch (e) {
            }
        }
    }

    function onUpdate(dc as Graphics.Dc) as Void {
        var sw = dc.getWidth();
        var sh = dc.getHeight();
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_WHITE);
        dc.clear();
        dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_WHITE);

        var m = _m;
        var rowBytes = (_w + 7) / 8;
        var x0 = (sw - _w * m) / 2;
        if (_is2d) {
            var y0 = (sh - _h * m) / 2;
            for (var y = 0; y < _h; y++) {
                drawRow(dc, y * rowBytes, x0, y0 + y * m, m, m);
            }
        } else {
            drawRow(dc, 0, x0, (sh - _barH) / 2, m, _barH);
        }
    }

    // One matrix row; each run of dark modules becomes a single rectangle.
    private function drawRow(dc as Graphics.Dc, offset as Number, x0 as Number, y as Number,
                             m as Number, height as Number) as Void {
        var x = 0;
        while (x < _w) {
            if (isDark(offset, x)) {
                var start = x;
                while (x < _w && isDark(offset, x)) {
                    x++;
                }
                dc.fillRectangle(x0 + start * m, y, (x - start) * m, height);
            } else {
                x++;
            }
        }
    }

    private function isDark(offset as Number, x as Number) as Boolean {
        return ((_bits[offset + x / 8] >> (7 - x % 8)) & 1) == 1;
    }
}
