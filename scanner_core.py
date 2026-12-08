"""Educational multi-timeframe market scanner.
No broker connectivity and no order placement.
"""
import time
import requests

SYMBOLS = {
    "GOLD XAU/USD": "XAUUSD=X",
    "EUR/USD": "EURUSD=X",
    "GBP/USD": "GBPUSD=X",
    "USD/JPY": "JPY=X",
    "AUD/USD": "AUDUSD=X",
    "USD/CHF": "CHF=X",
    "USD/CAD": "CAD=X",
    "NZD/USD": "NZDUSD=X",
}
BASE = "https://query1.finance.yahoo.com/v8/finance/chart/"
HEADERS = {"User-Agent": "Mozilla/5.0 (Android; GoldForexAI/1.1)"}
_CACHE = {}
_CACHE_SECONDS = 45


def fetch_chart(symbol, interval, period):
    key = (symbol, interval, period)
    cached = _CACHE.get(key)
    if cached and time.time() - cached[0] < _CACHE_SECONDS:
        return cached[1][:]
    response = requests.get(
        BASE + symbol,
        params={"interval": interval, "range": period, "includePrePost": "false"},
        headers=HEADERS, timeout=18
    )
    response.raise_for_status()
    data = response.json()
    node_list = data.get("chart", {}).get("result")
    if not node_list:
        err = data.get("chart", {}).get("error") or {}
        raise ValueError(err.get("description", "No market data returned"))
    node = node_list[0]
    times = node.get("timestamp") or []
    quote = node.get("indicators", {}).get("quote", [{}])[0]
    rows = []
    for i, stamp in enumerate(times):
        try:
            vals = [quote[k][i] for k in ("open", "high", "low", "close")]
            if any(v is None for v in vals):
                continue
            o, h, l, c = map(float, vals)
            rows.append({"time": int(stamp), "open": o, "high": h, "low": l, "close": c})
        except (IndexError, KeyError, TypeError, ValueError):
            continue
    _CACHE[key] = (time.time(), rows)
    return rows[:]


def aggregate(rows, seconds):
    if not rows:
        return []
    buckets = {}
    for row in rows:
        key = row["time"] // seconds * seconds
        if key not in buckets:
            buckets[key] = {"time": key, "open": row["open"], "high": row["high"],
                            "low": row["low"], "close": row["close"]}
        else:
            bar = buckets[key]
            bar["high"] = max(bar["high"], row["high"])
            bar["low"] = min(bar["low"], row["low"])
            bar["close"] = row["close"]
    # Exclude the currently forming aggregate bar to reduce false pattern triggers.
    values = [buckets[k] for k in sorted(buckets)]
    return values[:-1] if len(values) > 1 else values


def ema(values, period):
    alpha = 2.0 / (period + 1.0)
    out = [values[0]]
    for value in values[1:]:
        out.append(alpha * value + (1.0 - alpha) * out[-1])
    return out


def rsi(values, period=14):
    if len(values) < period + 1:
        return None
    changes = [values[i] - values[i-1] for i in range(1, len(values))]
    gains = [max(x, 0.0) for x in changes]
    losses = [max(-x, 0.0) for x in changes]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def analyse(rows):
    if len(rows) < 55:
        return None
    closes = [x["close"] for x in rows]
    e20, e50 = ema(closes, 20), ema(closes, 50)
    current, previous = rows[-1], rows[-2]
    current_rsi = rsi(closes)
    if current_rsi is None:
        return None
    recent = rows[-21:-1]
    support = min(x["low"] for x in recent)
    resistance = max(x["high"] for x in recent)
    price = current["close"]
    bullish = bearish = 0
    clues = []

    if e20[-1] > e50[-1]:
        bullish += 1
        clues.append("EMA20 above EMA50")
    elif e20[-1] < e50[-1]:
        bearish += 1
        clues.append("EMA20 below EMA50")
    if price > e20[-1]:
        bullish += 1
    elif price < e20[-1]:
        bearish += 1
    if 50 < current_rsi < 70:
        bullish += 1
        clues.append("RSI positive zone")
    elif 30 < current_rsi < 50:
        bearish += 1
        clues.append("RSI negative zone")
    elif current_rsi >= 70:
        clues.append("RSI elevated; momentum may be stretched")
    elif current_rsi <= 30:
        clues.append("RSI low; momentum may be stretched")

    prev_bear = previous["close"] < previous["open"]
    prev_bull = previous["close"] > previous["open"]
    now_bull = current["close"] > current["open"]
    now_bear = current["close"] < current["open"]
    if prev_bear and now_bull and current["close"] > previous["open"] and current["open"] < previous["close"]:
        bullish += 1
        clues.append("possible bullish engulfing candle")
    elif prev_bull and now_bear and current["open"] > previous["close"] and current["close"] < previous["open"]:
        bearish += 1
        clues.append("possible bearish engulfing candle")

    if price > resistance:
        bullish += 1
        clues.append("above recent 20-bar high")
    elif price < support:
        bearish += 1
        clues.append("below recent 20-bar low")

    if bullish >= bearish + 2:
        bias = "BULLISH WATCH"
    elif bearish >= bullish + 2:
        bias = "BEARISH WATCH"
    else:
        bias = "MIXED / WAIT"

    scenario = {
        "BULLISH WATCH": "Positive scenario to study: monitor whether price holds above EMA20; no trade instruction.",
        "BEARISH WATCH": "Negative scenario to study: monitor whether price remains below EMA20; no trade instruction.",
        "MIXED / WAIT": "No clear agreement. Observe recent support and resistance for a confirmed move."
    }[bias]
    return {"bias": bias, "price": price, "rsi": current_rsi,
            "support": support, "resistance": resistance,
            "scenario": scenario, "clues": clues}


def scan_one(name, symbol):
    intraday = fetch_chart(symbol, "1m", "7d")
    daily = fetch_chart(symbol, "1d", "1y")
    frames = {
        "1m": intraday,
        "5m": aggregate(intraday, 300),
        "15m": aggregate(intraday, 900),
        "1h": aggregate(intraday, 3600),
        "4h": aggregate(intraday, 14400),
        "1D": daily[:-1] if len(daily) > 1 else daily,
    }
    analyses = {tf: result for tf, bars in frames.items()
                if (result := analyse(bars)) is not None}
    bullish = [tf for tf, x in analyses.items() if x["bias"] == "BULLISH WATCH"]
    bearish = [tf for tf, x in analyses.items() if x["bias"] == "BEARISH WATCH"]
    if len(bullish) >= 3:
        bias, agreement = "BULLISH WATCH", bullish
    elif len(bearish) >= 3:
        bias, agreement = "BEARISH WATCH", bearish
    else:
        bias, agreement = "MIXED / WAIT", []
    primary = analyses.get("1h") or analyses.get("15m") or (next(iter(analyses.values())) if analyses else None)
    if not primary:
        return {
            "name": name, "bias": "DATA UNAVAILABLE", "timeframes_agree": "Insufficient history",
            "price_text": "—", "rsi_text": "—", "support_text": "—",
            "resistance_text": "—", "scenario": "Not enough usable data from the data provider.",
            "alert": False
        }
    return {
        "name": name, "bias": bias,
        "timeframes_agree": ", ".join(agreement) if agreement else "No 3-TF agreement",
        "price_text": f'{primary["price"]:.5f}',
        "rsi_text": f'{primary["rsi"]:.1f}',
        "support_text": f'{primary["support"]:.5f}',
        "resistance_text": f'{primary["resistance"]:.5f}',
        "scenario": primary["scenario"],
        "alert": bool(agreement),
    }


def scan_all(selected):
    output = []
    for name, symbol in selected.items():
        try:
            output.append(scan_one(name, symbol))
        except Exception as exc:
            output.append({
                "name": name, "bias": "DATA UNAVAILABLE", "timeframes_agree": "—",
                "price_text": "—", "rsi_text": "—", "support_text": "—",
                "resistance_text": "—", "scenario": f"Data unavailable: {str(exc)[:90]}",
                "alert": False
            })
    return output
