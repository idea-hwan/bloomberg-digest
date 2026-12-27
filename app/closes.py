"""Daily closes for the eleven quotes. A missing print is left blank."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.paths import ROOT
from app.preview import market_label

KST = ZoneInfo("Asia/Seoul")
ET = ZoneInfo("America/New_York")
TOKYO = ZoneInfo("Asia/Tokyo")

# Session close, in the exchange's own clock. A bar is used only after this.
ASIA_CLOSE = time(16, 0)
US_CLOSE = time(16, 0)

YAHOO = {
    "S&P 500": ("^GSPC", ET),
    "Nasdaq 100": ("^NDX", ET),
    "KOSPI": ("^KS11", KST),
    "Nikkei": ("^N225", TOKYO),
    "US 10Y": ("^TNX", ET),
    "Brent": ("BZ=F", ET),
}
BINANCE = {"Bitcoin": "BTCUSDT", "PAXG": "PAXGUSDT"}
LETTER_CLOSES = ("S&P 500", "Nasdaq 100", "US 10Y", "USD/KRW", "Bloomberg Dollar", "Brent")
NOTE_ORDER = (
    "S&P 500",
    "Nasdaq 100",
    "KOSPI",
    "Nikkei",
    "CSI 300",
    "US 10Y",
    "USD/KRW",
    "Bloomberg Dollar",
    "Brent",
    "PAXG",
    "Bitcoin",
)


def _get(url: str) -> dict | list:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode())


def _yahoo_history(symbol: str, zone: ZoneInfo) -> dict[date, float]:
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{urllib.parse.quote(symbol)}?range=2mo&interval=1d"
    )
    try:
        payload = _get(url)
    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError):
        return {}
    result = ((payload.get("chart") or {}).get("result") or [None])[0] or {}
    stamps = result.get("timestamp") or []
    closes = ((result.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    found: dict[date, float] = {}
    for stamp, close in zip(stamps, closes):
        if close is None:
            continue
        found[datetime.fromtimestamp(stamp, zone).date()] = float(close)
    return found


def _csi_history() -> dict[date, float]:
    sina = (
        "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
        "CN_MarketData.getKLineData?symbol=sh000300&scale=240&ma=no&datalen=60"
    )
    try:
        rows = _get(sina)
    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError):
        rows = []
    found: dict[date, float] = {}
    if isinstance(rows, list):
        for row in rows:
            try:
                found[date.fromisoformat(row["day"])] = float(row["close"])
            except (KeyError, TypeError, ValueError):
                continue
    if found:
        return found
    url = (
        "https://push2his.eastmoney.com/api/qt/stock/kline/get"
        "?secid=1.000300&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55"
        "&klt=101&fqt=0&end=20500101&lmt=60"
    )
    try:
        payload = _get(url)
    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError):
        return {}
    for line in ((payload.get("data") or {}).get("klines") or []):
        parts = str(line).split(",")
        if len(parts) < 3:
            continue
        try:
            found[date.fromisoformat(parts[0])] = float(parts[2])
        except ValueError:
            continue
    return found


def _binance_history(symbol: str, now: datetime) -> dict[date, float]:
    url = f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval=1d&limit=60"
    try:
        rows = _get(url)
    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError):
        return {}
    found: dict[date, float] = {}
    current = now.astimezone(ZoneInfo("UTC"))
    for row in rows:
        opened = datetime.fromtimestamp(row[0] / 1000, ZoneInfo("UTC")).date()
        closed = datetime.fromtimestamp(row[6] / 1000, ZoneInfo("UTC"))
        if closed > current:
            continue
        found[opened] = float(row[4])
    return found


def _session_closed(day: date, now: datetime, zone: ZoneInfo, clock: time) -> bool:
    return now.astimezone(zone) >= datetime.combine(day, clock, tzinfo=zone)


def _format(name: str, value: float) -> str:
    if name == "US 10Y":
        return f"{value:.2f}%"
    if name == "USD/KRW":
        return f"₩{value:,.2f}"
    if name in {"Brent", "Bitcoin", "PAXG"}:
        return f"${value:,.2f}"
    if name == "Bloomberg Dollar":
        return f"{value:,.2f}"
    return f"{value:,.2f}"


def _change(name: str, previous: float, current: float) -> str:
    if name == "US 10Y":
        return f"{current - previous:+.2f}"
    if previous == 0:
        return ""
    return f"{(current - previous) / previous * 100:+.1f}%"


def _previous(series: dict[date, float], day: date) -> float | None:
    earlier = [stamp for stamp in series if stamp < day]
    if not earlier:
        return None
    return series[max(earlier)]


def _next_weekday(day: date) -> date:
    nxt = day + timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return nxt


def _letter_markets(root: Path, day: date) -> dict[str, str]:
    folder = root / "data" / "extracted" / "morning5" / day.isoformat()
    if not folder.is_dir():
        return {}
    found: dict[str, str] = {}
    for path in folder.glob("*.json"):
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for market in row.get("markets") or []:
            name = market_label(market.get("name") or "")
            if name in LETTER_CLOSES and market.get("value"):
                found[name] = market["value"]
    return found


def _letter_number(value: str) -> float | None:
    cleaned = value.replace("₩", "").replace("$", "").replace("%", "").replace(",", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def refresh_quote_notes(root: Path | None = None, today: date | None = None, now: datetime | None = None) -> None:
    """Write closing prints for recent weekdays. Later letters replace Yahoo for the six morning quotes."""
    root = ROOT if root is None else root
    now = now or datetime.now(KST)
    today = today or now.astimezone(KST).date()
    start = today - timedelta(days=40)

    histories: dict[str, dict[date, float]] = {}
    zones: dict[str, ZoneInfo] = {}
    for name, (symbol, zone) in YAHOO.items():
        histories[name] = _yahoo_history(symbol, zone)
        zones[name] = zone
    histories["CSI 300"] = _csi_history()
    zones["CSI 300"] = KST
    for name, symbol in BINANCE.items():
        histories[name] = _binance_history(symbol, now)

    letter_by_session: dict[date, dict[str, float]] = {}
    cursor = start
    while cursor <= today:
        if cursor.weekday() < 5:
            printed = _letter_markets(root, _next_weekday(cursor))
            parsed = {}
            for name, value in printed.items():
                number = _letter_number(value)
                if number is not None:
                    parsed[name] = (value, number)
            if parsed:
                letter_by_session[cursor] = parsed
        cursor += timedelta(days=1)

    folder = root / "data" / "notes" / "quotes"
    folder.mkdir(parents=True, exist_ok=True)
    day = start
    while day <= today:
        if day.weekday() >= 5:
            day += timedelta(days=1)
            continue
        rows = []
        for name in NOTE_ORDER:
            value = None
            previous = None
            shown = None
            if name in letter_by_session.get(day, {}):
                shown, value = letter_by_session[day][name]
                previous_letter = letter_by_session.get(_previous_weekday(day), {}).get(name)
                previous = previous_letter[1] if previous_letter else None
            elif name in histories:
                series = histories[name]
                zone = zones.get(name, ZoneInfo("UTC"))
                clock = ASIA_CLOSE if zone in {KST, TOKYO} else US_CLOSE
                if name in BINANCE:
                    ready = day in series
                else:
                    ready = day in series and _session_closed(day, now, zone, clock)
                if ready:
                    value = series[day]
                    previous = _previous(series, day)
            if value is None:
                continue
            change = _change(name, previous, value) if previous is not None else ""
            rows.append({"name": name, "value": shown or _format(name, value), "change": change})
        if rows:
            path = folder / f"{day.isoformat()}.json"
            kept = {row["name"]: row for row in rows}
            if path.is_file():
                try:
                    old = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    old = {}
                for row in old.get("quotes") or []:
                    name = row.get("name")
                    if not name or not row.get("value"):
                        continue
                    if name not in kept:
                        kept[name] = row
                    elif not kept[name].get("change") and row.get("change"):
                        kept[name]["change"] = row["change"]
            ordered = [kept[name] for name in NOTE_ORDER if name in kept]
            path.write_text(json.dumps({"quotes": ordered}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        day += timedelta(days=1)


def _previous_weekday(day: date) -> date:
    prev = day - timedelta(days=1)
    while prev.weekday() >= 5:
        prev -= timedelta(days=1)
    return prev
