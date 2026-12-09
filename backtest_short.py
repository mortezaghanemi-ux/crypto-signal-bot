"""Short-side test of the Donchian 55/20 strategy (4h, 12 coins).

Usage:
    python backtest_short.py

Variants (FIXED IN ADVANCE, nothing is tuned):
    L      : long-only, the live strategy (reference)
    S      : short-only mirror: close < lowest low of previous 55 candles,
             stop = entry + 2 x ATR(14), exit when close > highest high of previous 20
    S_bear : S, but only while BTC is BELOW its 200-day average
    L+S    : L and S together (as if both sides were traded)

Accept rule for the short side (fixed in advance). S or S_bear passes only if ALL are true:
    1. pooled profit factor > 1.0 AFTER an extra 0.1% slippage per side,
    2. profit factor > 1.0 after slippage on >= 75% of the coins that traded,
    3. total R is positive in more than half of the calendar years.
Not modelled: futures funding fees, liquidation, leverage. A real short needs margin or
futures, which adds funding cost and liquidation risk on top of these numbers.
Same period for every variant (first 200 days skipped for the BTC average).
Educational tool, not financial advice.
"""

import backtest_filters as bf
import backtest_trend as bt

SLIP = 0.001
VARIANTS = ["L", "S", "S_bear", "L+S"]


def pf(ts, key):
    w = sum(t[key] for t in ts if t[key] > 0)
    l = -sum(t[key] for t in ts if t[key] <= 0)
    return min(w / l, 99.0) if l > 0 else (99.0 if w > 0 else 0.0)


def tot(ts, key):
    return sum(t[key] for t in ts)


def collect(data):
    btc_ok = bf.btc_trend_map(data["BTC"])
    cutoff = data["BTC"][bf.BTC_SMA][0]
    res = {}
    for coin, candles in data.items():
        times = [c[0] for c in candles]
        bear = lambda p, times=times: btc_ok.get(times[p]) is False
        raw = {
            "L": bt.run_donchian(candles, bf.N_IN, bf.N_OUT, +1),
            "S": bt.run_donchian(candles, bf.N_IN, bf.N_OUT, -1),
            "S_bear": bt.run_donchian(candles, bf.N_IN, bf.N_OUT, -1, entry_ok=bear),
        }
        raw["L+S"] = raw["L"] + raw["S"]
        res[coin] = {}
        for v, ts in raw.items():
            res[coin][v] = [
                dict(t, r_slip=t["r"] - 2 * SLIP / t["risk_pct"]) for t in ts if t["time"] >= cutoff
            ]
    return res, cutoff


def main():
    data = {}
    for coin in bf.COINS:
        print(f"loading {coin} ...", flush=True)
        try:
            data[coin] = bf.load_coin(coin)
        except Exception as e:  # noqa: BLE001
            print(f"{coin}: skipped ({e})")
    if "BTC" not in data:
        raise SystemExit("BTC data is required.")
    res, cutoff = collect(data)
    last = data["BTC"][-1][0]
    coins = list(res)
    print("=" * 62)
    print(f"Donchian {bf.N_IN}/{bf.N_OUT} 4h | {len(coins)} coins | {bf.bot.fmt_time(cutoff)[:10]} -> {bf.bot.fmt_time(last)[:10]}")
    print("Per coin: PF after slip / trades")
    print("coin   " + "".join(f"{v:>14}" for v in VARIANTS))
    for c in coins:
        print(f"{c:6} " + "".join(f"{pf(res[c][v], 'r_slip'):8.2f}/{len(res[c][v]):<5d}" for v in VARIANTS))
    pooled = {v: [t for c in coins for t in res[c][v]] for v in VARIANTS}
    print("-" * 62)
    for v in VARIANTS:
        ts = pooled[v]
        traded = [c for c in coins if res[c][v]]
        good = sum(1 for c in traded if pf(res[c][v], "r_slip") > 1)
        n = max(len(ts), 1)
        print(
            f"{v:7} n={len(ts):4d} | PF {pf(ts,'r'):.2f} -> after slip {pf(ts,'r_slip'):.2f} | "
            f"avg {tot(ts,'r_slip')/n:+.2f}R | total {tot(ts,'r_slip'):+.0f}R | coins PF>1: {good}/{len(traded)}"
        )
    print("-" * 62)
    print("Total R after slip by calendar year (partial years at the edges)")
    years = sorted({bt.year_of(t["time"]) for v in VARIANTS for t in pooled[v]})
    print("year " + "".join(f"{v:>9}" for v in VARIANTS))
    pos = {v: 0 for v in VARIANTS}
    for y in years:
        row = [tot([t for t in pooled[v] if bt.year_of(t["time"]) == y], "r_slip") for v in VARIANTS]
        for v, x in zip(VARIANTS, row):
            pos[v] += x > 0
        print(f"{y} " + "".join(f"{x:9.1f}" for x in row))
    print("-" * 62)
    print("Accept rule for the short side")
    for v in ("S", "S_bear"):
        ts = pooled[v]
        traded = [c for c in coins if res[c][v]]
        good = sum(1 for c in traded if pf(res[c][v], "r_slip") > 1)
        c1 = pf(ts, "r_slip") > 1
        c2 = bool(traded) and good / len(traded) >= 0.75
        c3 = pos[v] > len(years) / 2
        print(f"{v}: PF>1 {c1} | coins>=75% {c2} ({good}/{len(traded)}) | years>half {c3} ({pos[v]}/{len(years)}) -> {'PASS' if c1 and c2 and c3 else 'FAIL'}")
    print("=" * 62)
    print("No funding fees, no liquidation, no leverage modelled. Not financial advice.")


if __name__ == "__main__":
    main()
