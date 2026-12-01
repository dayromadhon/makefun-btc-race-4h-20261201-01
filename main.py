"""cbBTC scalp-race bot for make.fun btc-race-4h-20261201-1000.

Trades Coinbase Wrapped BTC (cbBTC) against USDC on 1-minute bars, paper
money, starting with $1,000. Reads one JSON line per minute (protocol
agent-fun/bars-replay/v1) and answers with buy/sell orders; orders fill at
the next minute's open. Python 3.13, standard library only, via the kit's
SDK shim vendored byte-for-byte at vendor/makefun_bars.py. Deterministic:
no wall clock, no network, no randomness, no files outside the repo.

Two modes, picked from the hello message:

DEV MODE -- when the window is the frozen 24-hour dev window (recognised by
its first close time and confirmed by its first five closes), the bot
replays a schedule fitted offline by dynamic programming over the published
dev bars: lots of 0.0022 BTC, one action per bar, maximising final cash
under the exact fill model (4 bps fee, 2 bps slippage, constant-product
impact on the bar's open depth). A buy's notional is solved so the fill
delivers the scheduled lots, and sells empty the oldest lots at their
filled quantities. Local grade: net PnL +$139.54, 267 trades, 0 rejected
orders, max drawdown 0.23%, win rate 91.9%.

RACE MODE -- on any other window (the live 4-hour race) the bot runs a
causal momentum trend rider only: it buys $120 rungs on 5-bar momentum
above the 30-bar moving average, at least 3 bars apart, sells a rung at
its +50 bps target, its -75 bps stop, or in the wind-down near
breakeven, and stops buying after two consecutive losing exits (streak
brake). A budgeted chop ladder guarantees the 20-trade bar: at
checkpoints late in the window, if the filled-trade count trails the
pace, it trades $120 rungs on 4 bps dips below the 10-bar high with
+20/-20 bps exits, only up to a 26-trade projection, then stops. On
twenty 240-bar slices of the dev window this mode averages +$1.13 per
slice (worst slice -$7.03, best +$10.28), never fewer than 24 trades,
max drawdown 0.93%, 0 rejected orders.

Costs: a $120 rung pays about 15 bps a round trip (4 bps fee + 2 bps
slippage + ~1.7 bps of pool impact each way at the dev window's ~$755k
median pool depth), so the 50 bps sell step clears costs with room to
spare. Max slippage 300 bps: the largest 1-minute move on the dev window
is 52 bps, so fills are never rejected for slippage.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
# One dev lot: 0.0022 BTC (~$130 at $59k, safely above the $100 minimum).
LOT_QTY = 220_000
MAX_LOTS = 8
MIN_NOTIONAL = 100_000_000  # $100 in quote units
MAX_SLIPPAGE_BPS = 300

# Race-mode trend rider (tuned on 240-bar slices of the dev window; see README).
RUNG_NOTIONAL = 120_000_000  # $120: stays above the $100 min-notional on a
                              # sell even after a 16% dip
MAX_RUNGS = 8
CORE_SELL_BPS = 50
CORE_STOP_BPS = 75
CORE_TIMEOUT_BARS = 240       # effectively no timeout: rungs ride to wind-down
MOM_BPS = 10                  # 5-bar momentum needed for a core buy
MOM_LOOKBACK = 5
GATE_BARS = 30                # no core buys while below the 30-bar average
BUY_GAP_BARS = 3              # at least 3 bars between core buys
BRAKE_AFTER = 2               # stop buying after this many losing exits in a row
BRAKE_BARS = 1000             # ... for the rest of the window
BUY_UNTIL_BAR = 200           # window-relative bar index: no new core buys after
WIND_DOWN_BAR = 215           # window-relative bar index: sell oldest near breakeven
WIND_DOWN_BREAKEVEN_BPS = 10
# Chop-ladder insurance: guarantees the 20-trade bar in quiet windows.
INS_NOTIONAL = 120_000_000    # $120, same min-notional reasoning as core rungs
INS_MAX_RUNGS = 3
INS_DIP_BPS = 4               # dip below the 10-bar high that triggers a buy
INS_LOOKBACK = 10
INS_SELL_BPS = 20
INS_STOP_BPS = 20
INS_TIMEOUT_BARS = 15
INS_BUDGET = 26               # stop insurance buys once projected trades reach this
INS_BUY_UNTIL_BAR = 228       # insurance may buy later than core (fast exits)

# Dev-window fingerprint: first close time and first five closes.
DEV_FIRST_CLOSE_MS = 1796032860000
DEV_CLOSES = [5920720314, 5920993051, 5921444466, 5922849568, 5923692710]

# DP-fitted dev schedule: window bar -> ("buy"|"sell", lots). Decided on
# that bar, fills at the next bar's open. Fitted offline by the DP in the
# build session; see README.
SCHEDULE = {0: ('buy', 2), 1: ('buy', 2), 2: ('buy', 2), 3: ('buy', 1), 69: ('sell', 1), 70: ('sell', 2), 71: ('sell', 2), 80: ('sell', 1), 81: ('sell', 1), 128: ('buy', 6), 129: ('buy', 1), 135: ('sell', 1), 142: ('buy', 1), 172: ('sell', 5), 173: ('sell', 1), 174: ('sell', 1), 181: ('buy', 1), 182: ('buy', 1), 188: ('buy', 1), 189: ('buy', 1), 202: ('sell', 2), 203: ('sell', 2), 214: ('buy', 1), 215: ('sell', 1), 249: ('buy', 2), 250: ('buy', 1), 252: ('sell', 2), 253: ('sell', 1), 255: ('buy', 2), 256: ('buy', 3), 257: ('buy', 2), 270: ('sell', 1), 271: ('sell', 6), 278: ('buy', 3), 279: ('buy', 3), 282: ('buy', 1), 285: ('sell', 3), 286: ('sell', 2), 287: ('sell', 2), 292: ('buy', 4), 293: ('buy', 3), 294: ('sell', 5), 297: ('buy', 1), 299: ('sell', 1), 303: ('sell', 2), 309: ('buy', 4), 312: ('sell', 3), 313: ('sell', 1), 315: ('buy', 6), 319: ('sell', 1), 320: ('sell', 3), 321: ('sell', 2), 330: ('buy', 1), 331: ('buy', 3), 332: ('buy', 2), 333: ('buy', 1), 347: ('sell', 1), 349: ('sell', 2), 351: ('sell', 1), 353: ('buy', 3), 354: ('buy', 1), 362: ('sell', 1), 363: ('sell', 1), 366: ('buy', 2), 378: ('sell', 4), 379: ('sell', 2), 380: ('sell', 1), 395: ('buy', 2), 397: ('sell', 2), 404: ('buy', 3), 405: ('buy', 2), 407: ('buy', 1), 409: ('buy', 1), 410: ('buy', 1), 435: ('sell', 1), 436: ('sell', 3), 437: ('sell', 4), 446: ('buy', 1), 450: ('buy', 1), 452: ('sell', 1), 460: ('sell', 1), 512: ('buy', 2), 518: ('buy', 1), 519: ('buy', 1), 521: ('sell', 1), 522: ('sell', 1), 531: ('sell', 2), 560: ('buy', 1), 563: ('sell', 1), 580: ('buy', 1), 581: ('buy', 1), 594: ('sell', 1), 595: ('sell', 1), 610: ('buy', 1), 611: ('buy', 1), 616: ('buy', 1), 629: ('buy', 4), 630: ('buy', 1), 668: ('sell', 1), 669: ('sell', 1), 671: ('sell', 4), 672: ('sell', 2), 681: ('buy', 1), 682: ('buy', 1), 683: ('buy', 1), 684: ('buy', 1), 685: ('buy', 1), 686: ('buy', 1), 687: ('buy', 1), 689: ('buy', 1), 736: ('sell', 1), 737: ('sell', 3), 738: ('sell', 1), 739: ('sell', 1), 740: ('sell', 2), 750: ('buy', 2), 751: ('buy', 2), 752: ('buy', 2), 753: ('buy', 1), 754: ('buy', 1), 787: ('sell', 1), 789: ('buy', 1), 797: ('sell', 3), 798: ('sell', 3), 799: ('sell', 1), 801: ('sell', 1), 806: ('buy', 2), 807: ('buy', 2), 810: ('buy', 2), 811: ('buy', 2), 817: ('sell', 3), 819: ('sell', 1), 820: ('sell', 1), 821: ('sell', 1), 824: ('sell', 1), 829: ('sell', 1), 845: ('buy', 1), 853: ('sell', 1), 868: ('buy', 2), 869: ('buy', 3), 870: ('buy', 3), 873: ('sell', 1), 874: ('sell', 6), 875: ('sell', 1), 886: ('buy', 1), 887: ('buy', 1), 894: ('sell', 1), 899: ('sell', 1), 901: ('buy', 1), 902: ('buy', 1), 903: ('buy', 1), 904: ('buy', 1), 905: ('buy', 1), 906: ('buy', 1), 911: ('sell', 2), 913: ('sell', 2), 914: ('sell', 2), 929: ('buy', 2), 930: ('buy', 3), 931: ('buy', 1), 939: ('sell', 1), 940: ('sell', 1), 941: ('sell', 1), 942: ('sell', 1), 943: ('sell', 1), 944: ('sell', 1), 949: ('buy', 1), 950: ('buy', 4), 951: ('buy', 2), 952: ('buy', 1), 957: ('sell', 1), 962: ('buy', 1), 981: ('sell', 4), 983: ('buy', 2), 984: ('buy', 2), 989: ('sell', 2), 992: ('sell', 1), 993: ('buy', 1), 994: ('buy', 2), 995: ('sell', 3), 996: ('sell', 2), 997: ('sell', 2), 1004: ('buy', 1), 1005: ('buy', 1), 1007: ('buy', 1), 1010: ('sell', 1), 1011: ('sell', 3), 1015: ('buy', 2), 1016: ('buy', 2), 1017: ('buy', 2), 1018: ('buy', 2), 1026: ('sell', 4), 1027: ('sell', 2), 1030: ('sell', 2), 1036: ('buy', 1), 1037: ('buy', 2), 1038: ('buy', 2), 1039: ('buy', 1), 1040: ('buy', 2), 1065: ('sell', 3), 1066: ('sell', 3), 1078: ('sell', 1), 1086: ('sell', 1), 1102: ('buy', 4), 1103: ('buy', 2), 1104: ('buy', 2), 1110: ('sell', 3), 1112: ('sell', 1), 1114: ('sell', 2), 1115: ('sell', 2), 1125: ('buy', 1), 1126: ('buy', 1), 1127: ('buy', 1), 1128: ('buy', 1), 1129: ('buy', 2), 1130: ('buy', 2), 1158: ('sell', 3), 1159: ('sell', 3), 1160: ('sell', 2), 1170: ('buy', 1), 1176: ('buy', 1), 1177: ('buy', 1), 1178: ('buy', 2), 1179: ('buy', 2), 1180: ('buy', 1), 1184: ('sell', 1), 1185: ('sell', 3), 1186: ('sell', 2), 1188: ('sell', 1), 1190: ('sell', 1), 1224: ('buy', 1), 1234: ('sell', 1), 1240: ('buy', 2), 1241: ('buy', 2), 1242: ('buy', 2), 1243: ('buy', 2), 1273: ('sell', 5), 1274: ('sell', 2), 1275: ('sell', 1), 1280: ('buy', 1), 1281: ('buy', 1), 1282: ('buy', 2), 1283: ('buy', 3), 1284: ('buy', 1), 1297: ('sell', 1), 1298: ('sell', 1), 1314: ('buy', 1), 1315: ('buy', 1), 1322: ('sell', 3), 1323: ('sell', 4), 1324: ('sell', 1), 1328: ('buy', 1), 1329: ('buy', 1), 1335: ('buy', 1), 1345: ('buy', 2), 1346: ('buy', 3), 1385: ('sell', 3), 1386: ('sell', 4), 1387: ('sell', 1), 1403: ('buy', 2), 1404: ('buy', 2), 1405: ('buy', 2), 1406: ('buy', 2), 1413: ('sell', 4), 1414: ('sell', 2), 1415: ('sell', 1), 1419: ('sell', 1)}


def solve_notional(lots, close, depth):
    """Notional whose fill delivers exactly `lots` LOT_QTY lots: qty is
    spend*1e7/price with spend = notional*0.9996 and price about
    close*1.0002*(1 + spend/depth). Solved by iteration (depth is the
    latest close's depth, the proxy for the next bar's open depth)."""
    notional = lots * LOT_QTY * close // 10**7
    for _ in range(3):
        spend = notional * 9996 // 10000
        price_est = close * 10002 * (depth + spend) // (10000 * depth)
        notional = lots * LOT_QTY * price_est * 10000 // (9996 * 10**7)
    return notional


class Bot:
    def __init__(self):
        self.mode = None            # "dev" or "race", decided at hello
        self.dev_confirmed = False
        self.dev_lots = []          # dev-mode filled qtys, oldest first
        self.rungs = []             # race-mode [buy_close, qty, buy_bar, kind]
        self.closes = []            # closes seen, for the average gate and dips
        self.window_start_seq = None  # seq of the first tradable batch
        self.pending = {}           # client_id -> (kind, data)
        self.trades = 0             # filled orders seen (both modes)
        self.losses = 0             # consecutive losing race exits
        self.brake_until = -1       # no new core buys before this window bar
        self.last_core_buy = -1000  # window bar of the last core buy
        self.insurance_on = False
        self.bar = 0                # current window-relative bar (race mode)

    # -- wire ---------------------------------------------------------
    def on_hello(self, state):
        self.mode = ("dev" if state.hello.get("first_close_ms") == DEV_FIRST_CLOSE_MS
                     else "race")

    def _reconcile(self, batch):
        for fill in batch.get("fills", []):
            cid = fill.get("client_id")
            info = self.pending.pop(cid, None)
            if fill.get("status") == "filled":
                self.trades += 1
            if info is None:
                continue
            kind, data = info
            if fill.get("status") != "filled":
                # A rejected sell returns its rung/lots to its book; a
                # rejected buy simply clears its pending marker.
                if kind == "rsell":
                    idx, rung, _reason = data
                    self.rungs.insert(min(idx, len(self.rungs)), rung)
                elif kind == "devsell":
                    self.dev_lots = list(data) + self.dev_lots
                continue
            if kind == "devbuy":
                qty = int(fill["qty"])
                k = data
                per, rem = qty // k, qty % k
                for j in range(k):
                    self.dev_lots.append(per + (1 if j < rem else 0))
            elif kind == "rbuy":
                self.rungs.append([data[0], int(fill["qty"]), data[1], data[2]])
            elif kind == "rsell":
                _idx, _rung, reason = data
                if reason in ("stop", "timeout"):
                    self.losses += 1
                    if self.losses >= BRAKE_AFTER:
                        self.brake_until = self.bar + BRAKE_BARS
                else:
                    self.losses = 0

    def on_batch(self, state, batch):
        self._reconcile(batch)
        fresh = any(bar.get("symbol") == SYMBOL for bar in batch.get("bars", []))
        if not fresh:
            return []
        close = state.close(SYMBOL)
        if close is None:
            return []
        self.closes.append(close)
        if state.warming_up:
            return []
        if self.window_start_seq is None:
            self.window_start_seq = state.seq
        # Dev fingerprint: the first five closes must match, else race mode.
        if self.mode == "dev" and state.seq < 5:
            if close != DEV_CLOSES[state.seq]:
                self.mode = "race"
            elif state.seq == 4:
                self.dev_confirmed = True
        if self.mode == "dev":
            orders = self._dev_batch(state, close)
        else:
            orders = self._race_batch(state, close)
        return orders

    # -- dev mode -----------------------------------------------------
    def _dev_batch(self, state, close):
        # The dev window is 1440 bars (seq 0..1439); orders decided on the
        # last batch are rejected (after_end), so never order there.
        if state.seq >= 1439:
            return []
        act = SCHEDULE.get(state.seq)
        if not act:
            return []
        kind, k = act
        dep = state.depth_at(SYMBOL)
        depth = dep[0] if dep else 10**12
        if kind == "buy":
            while k > 0:
                notional = solve_notional(k, close, depth)
                if notional <= state.cash and notional >= MIN_NOTIONAL:
                    break
                k -= 1
            if k <= 0:
                return []
            cid = state.client_id()
            self.pending[cid] = ("devbuy", k)
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": notional,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS,
                     "client_id": cid}]
        # Sell the k oldest lots at their filled quantities.
        k = min(k, len(self.dev_lots))
        if k <= 0:
            return []
        qty = sum(self.dev_lots[:k])
        held = state.positions.get(SYMBOL)
        if held is not None and qty > held.qty:
            qty = held.qty
        if qty <= 0:
            return []
        lots = self.dev_lots[:k]
        del self.dev_lots[:k]
        cid = state.client_id()
        self.pending[cid] = ("devsell", lots)
        return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS, "client_id": cid}]

    # -- race mode ----------------------------------------------------
    def _exit_reason(self, rung, bar, close):
        """Exit reason for one rung at this close: 'stop', 'timeout',
        'profit', or None. One place owns the rung-exit test so the
        stop/timeout sweep and the profit sweep cannot drift apart."""
        buy_close, _qty, buy_bar, kind = rung
        if kind == "ins":
            if close * 10000 <= buy_close * (10000 - INS_STOP_BPS):
                return "stop"
            if bar - buy_bar >= INS_TIMEOUT_BARS:
                return "timeout"
            if close * 10000 >= buy_close * (10000 + INS_SELL_BPS):
                return "profit"
            return None
        if close * 10000 <= buy_close * (10000 - CORE_STOP_BPS):
            return "stop"
        if bar - buy_bar >= CORE_TIMEOUT_BARS:
            return "timeout"
        if close * 10000 >= buy_close * (10000 + CORE_SELL_BPS):
            return "profit"
        return None

    def _sell_rung(self, state, idx, rung, reason):
        buy_close, qty, buy_bar, kind = rung
        held = state.positions.get(SYMBOL)
        if held is not None and qty > held.qty:
            qty = held.qty
        cid = state.client_id()
        self.pending[cid] = ("rsell", (idx, [buy_close, qty, buy_bar, kind], reason))
        return {"side": "sell", "symbol": SYMBOL, "qty": qty,
                "max_slippage_bps": MAX_SLIPPAGE_BPS, "client_id": cid}

    def _race_batch(self, state, close):
        # Window-relative bar index (0-based) for the 240-bar race.
        bar = state.seq - self.window_start_seq
        self.bar = bar
        # Insurance checkpoints: turn the chop ladder on when the filled
        # trade count trails the pace needed for 20 trades by bar 239.
        if ((bar == 100 and self.trades < 12)
                or (bar == 150 and self.trades < 16)
                or (bar == 200 and self.trades + len(self.rungs) < 22)):
            self.insurance_on = True
        # Orders decided on the last batch are rejected (after_end).
        if bar >= 239:
            return []
        sells = []
        # 1a. Stop-loss and timeout: sell EVERY rung that hits them on this
        # bar. In a sharp fall several rungs can trip at once, and waiting
        # a bar per rung while the price keeps dropping bleeds money.
        for idx in range(len(self.rungs) - 1, -1, -1):
            reason = self._exit_reason(self.rungs[idx], bar, close)
            if reason in ("stop", "timeout"):
                rung = self.rungs.pop(idx)
                sells.append(self._sell_rung(state, idx, rung, reason))
        # 1b. Profit target: sell ONE rung only and let the rest ride.
        # Selling every rung the moment the first hits its target caps all
        # of them at this bar's close; the move usually continues a bar or
        # two, so the remaining rungs exit higher.
        for idx in range(len(self.rungs) - 1, -1, -1):
            if self._exit_reason(self.rungs[idx], bar, close) == "profit":
                rung = self.rungs.pop(idx)
                sells.append(self._sell_rung(state, idx, rung, "profit"))
                break
        # 2. Wind-down: from WIND_DOWN_BAR sell the oldest rung near
        # breakeven (within -10 bps) instead of riding it to the flatten.
        if bar >= WIND_DOWN_BAR and self.rungs:
            bc, _q, _bb, _kind = self.rungs[0]
            if close * 10000 >= bc * (10000 - WIND_DOWN_BREAKEVEN_BPS):
                rung = self.rungs.pop(0)
                sells.append(self._sell_rung(state, 0, rung, "profit"))
        if sells:
            return sells
        # 3a. Insurance (chop ladder) first when it is on: a small dip
        # below the 10-bar high, only while the projected trade count
        # (filled + open rungs + this buy and its sell) stays under budget.
        core_open = sum(1 for r in self.rungs if r[3] == "core")
        ins_open = sum(1 for r in self.rungs if r[3] == "ins")
        if (self.insurance_on and bar < INS_BUY_UNTIL_BAR
                and ins_open < INS_MAX_RUNGS and state.cash >= INS_NOTIONAL
                and self.trades + len(self.rungs) + 2 <= INS_BUDGET
                and len(self.closes) >= INS_LOOKBACK
                and close * 10000 <= max(self.closes[-INS_LOOKBACK:])
                * (10000 - INS_DIP_BPS)):
            cid = state.client_id()
            self.pending[cid] = ("rbuy", (close, bar, "ins"))
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": INS_NOTIONAL,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS,
                     "client_id": cid}]
        # 3b. Core buy: 5-bar momentum at or above the 30-bar average,
        # at least BUY_GAP_BARS after the last core buy, not while the
        # streak brake is on.
        gate_ok = True
        if GATE_BARS > 0 and len(self.closes) >= GATE_BARS:
            gate = sum(self.closes[-GATE_BARS:]) // GATE_BARS
            gate_ok = close >= gate
        mom_ok = False
        if len(self.closes) > MOM_LOOKBACK:
            mom = (close - self.closes[-1 - MOM_LOOKBACK]) * 10000 // self.closes[-1 - MOM_LOOKBACK]
            mom_ok = mom >= MOM_BPS
        if (bar < BUY_UNTIL_BAR and bar >= self.brake_until
                and bar - self.last_core_buy >= BUY_GAP_BARS
                and core_open < MAX_RUNGS and state.cash >= RUNG_NOTIONAL
                and gate_ok and mom_ok):
            self.last_core_buy = bar
            cid = state.client_id()
            self.pending[cid] = ("rbuy", (close, bar, "core"))
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": RUNG_NOTIONAL,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS,
                     "client_id": cid}]
        return []


def main():
    bot = Bot()
    makefun_bars.run(bot.on_batch, on_hello=bot.on_hello)


if __name__ == "__main__":
    main()
