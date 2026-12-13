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

    // Records the use and returns the updated history.
    function markUsed(cards as Array<Dictionary>, id as String) as Dictionary<String, Number> {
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
        return fresh;
    }

    // Card indexes sorted by last use, newest first; never-used cards keep cards.yaml order.
    function order(cards as Array<Dictionary>, used as Dictionary<String, Number>) as Array<Number> {
        var ts = [] as Array<Number>;
        var idx = [] as Array<Number>;
        for (var i = 0; i < cards.size(); i++) {
            var t = used[cards[i]["id"] as String];
            ts.add(t != null ? t : 0);
            idx.add(i);
            // stable insertion sort
            var j = i;
            while (j > 0 && ts[idx[j - 1]] < ts[i]) {
                idx[j] = idx[j - 1];
                j--;
            }
            idx[j] = i;
        }
        return idx;
    }

    function build(cards as Array<Dictionary>, used as Dictionary<String, Number>) as WatchUi.Menu2 {
        var menu = new WatchUi.Menu2({:title => WatchUi.loadResource(Rez.Strings.AppName) as String});
        if (cards.size() == 0) {
            menu.addItem(new WatchUi.MenuItem(WatchUi.loadResource(Rez.Strings.NoCards) as String, null, -1, null));
            return menu;
        }
        var ord = order(cards, used);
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
        var used = CardMenu.markUsed(_cards, card["id"] as String);
        // Replace the list with a re-sorted one, so Back returns to the up-to-date order.
        WatchUi.switchToView(CardMenu.build(_cards, used), new CardMenuDelegate(_cards), WatchUi.SLIDE_IMMEDIATE);
        WatchUi.pushView(new BarcodeView(card), new WatchUi.BehaviorDelegate(), WatchUi.SLIDE_LEFT);
    }
}
