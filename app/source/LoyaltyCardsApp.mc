import Toybox.Application;
import Toybox.Lang;
import Toybox.WatchUi;

// Loyalty Cards / Věrnostní karty
// Fully offline: cards are compiled into the app from cards.yaml by tools/build.py.
class LoyaltyCardsApp extends Application.AppBase {

    function initialize() {
        AppBase.initialize();
    }

    function getInitialView() as [WatchUi.Views] or [WatchUi.Views, WatchUi.InputDelegates] {
        var cards = WatchUi.loadResource(Rez.JsonData.cards) as Array<Dictionary>;
        return [CardMenu.build(cards, CardMenu.lastUsed()), new CardMenuDelegate(cards)];
    }
}
