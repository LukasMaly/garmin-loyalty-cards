import Toybox.Application;
import Toybox.Lang;
import Toybox.Time;
import Toybox.WatchUi;

// Native system menu listing the cards, most recently used first.
module CardMenu {

    const STORAGE_KEY = "lastUsed";

    // card id -> last use (epoch seconds), kept on the watch
    function lastUsed() as Dictionary<String, Number> {
        var v = Application.Storage.getValue(STORAGE_KEY);
        if (v instanceof Dictionary) {
            return v as Dictionary<String, Number>;
        }
        return {} as Dictionary<String, Number>;
    }

    function markUsed(cards as Array<Dictionary>, id as String) as Void {
        var old = lastUsed();
        var fresh = {} as Dictionary<String, Number>;
        // keep only cards that still exist, so storage never grows
        for (var i = 0; i < cards.size(); i++) {
            var cid = cards[i]["id"] as String;
            var t = old[cid];
            if (t != null) {
                fresh[cid] = t;
            }
        }
        fresh[id] = Time.now().value();
        Application.Storage.setValue(STORAGE_KEY, fresh);
    }

    // Card indexes sorted by last use, newest first; never-used cards keep cards.yaml order.
    function order(cards as Array<Dictionary>) as Array<Number> {
        var used = lastUsed();
        var idx = [] as Array<Number>;
        var ts = [] as Array<Number>;
        for (var i = 0; i < cards.size(); i++) {
            var t = used[cards[i]["id"] as String];
            idx.add(i);
            ts.add(t != null ? t : 0);
            // stable insertion sort
            var j = idx.size() - 1;
            while (j > 0 && ts[j - 1] < ts[j]) {
                var ti = idx[j]; idx[j] = idx[j - 1]; idx[j - 1] = ti;
                var tt = ts[j]; ts[j] = ts[j - 1]; ts[j - 1] = tt;
                j--;
            }
        }
        return idx;
    }

    function build(cards as Array<Dictionary>) as WatchUi.Menu2 {
        var menu = new WatchUi.Menu2({:title => WatchUi.loadResource(Rez.Strings.AppName) as String});
        if (cards.size() == 0) {
            menu.addItem(new WatchUi.MenuItem(WatchUi.loadResource(Rez.Strings.NoCards) as String, null, -1, null));
            return menu;
        }
        var ord = order(cards);
        for (var k = 0; k < ord.size(); k++) {
            var i = ord[k];
            menu.addItem(new WatchUi.MenuItem(cards[i]["n"] as String, null, i, null));
        }
        return menu;
    }
}

class CardMenuDelegate extends WatchUi.Menu2InputDelegate {

    private var _cards as Array<Dictionary>;

    function initialize(cards as Array<Dictionary>) {
        Menu2InputDelegate.initialize();
        _cards = cards;
    }

    function onSelect(item as WatchUi.MenuItem) as Void {
        var i = item.getId() as Number;
        if (i < 0) {
            return;
        }
        var card = _cards[i];
        CardMenu.markUsed(_cards, card["id"] as String);
        // Replace the list with a re-sorted one, so Back returns to the up-to-date order.
        WatchUi.switchToView(CardMenu.build(_cards), new CardMenuDelegate(_cards), WatchUi.SLIDE_IMMEDIATE);
        WatchUi.pushView(new BarcodeView(card), new BarcodeDelegate(), WatchUi.SLIDE_LEFT);
    }
}
