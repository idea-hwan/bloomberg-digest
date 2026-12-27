from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.paths import ROOT

KST = ZoneInfo("Asia/Seoul")
ET = ZoneInfo("America/New_York")
SATURDAY_CLOSE_AT = time(9, 0)
YAHOO_FRIDAY_CLOSES = {"S&P 500": "^GSPC", "Nasdaq 100": "^NDX"}
BINANCE_FRIDAY_CLOSES = {"Bitcoin": "BTCUSDT", "PAXG": "PAXGUSDT"}

DAILY_SKIP = (
    "five things you need to know",
    "on the move",
    "what else we're reading",
    "what else we’re reading",
    "the week ahead",
    "word from",
    "one number to start your day",
    "one chart to start your day",
    "one map to start your day",
    "play alphadots",
)

THEMES = (
    ("Macro", ("금리", "국채", "년물", "yield", "yields", "treasury", "treasuries", "gilt", "길트", "부채", "물가", "인플레", "cpi", "pce", "연준", "재정", "디폴트", "ecb", "프랑스", "france", "佛", "이탈리아", "伊", "유로", "스페인", "영국", "英", "boe", "모기지", "듀레이션", "인상")),
    ("Geopolitics", ("유가", "원유", "브렌트", "brent", "사우디", "아람코", "호르무즈", "디젤", "중동", "러시아", "우크라", "이란", "푸틴", "항모", "메르츠", "하이브리드")),
    ("Tech", ("반도체", "엔비디아", "nvidia", "하이닉스", "삼성전자", "코어위브", "coreweave", "openai", "오픈ai", "스페이스x", "spacex", "ai", "알리바바", "딥시크", "뮤즈")),
)

WEEKDAYS = "월화수목금토일"
LATIN_ALIAS = re.compile(r"^[a-z0-9]+$")
LAYOUT_FROM = date(2026, 10, 23)
FULL_STORY_FROM = date(2026, 12, 10)
MARKET_NAMES = {
    "S&P 500 지수": "S&P 500",
    "나스닥 100 지수": "Nasdaq 100",
    "美 국채 10년물 금리": "US 10Y",
    "달러-원 환율": "USD/KRW",
    "블룸버그 달러 지수": "Bloomberg Dollar",
    "브렌트 원유 선물": "Brent",
}


def _skipped(heading: str) -> bool:
    return heading.casefold().startswith(DAILY_SKIP)


def five_lines(body: str) -> list[str]:
    return [part.strip() for part in (body or "").split("\n\n") if part.strip()]


def commentary_summary(body: str, limit: int = 900) -> str:
    """About ten lines. Later paragraphs stay off the page."""
    paragraphs = [re.sub(r"\s+", " ", part).strip() for part in re.split(r"\n\s*\n", body or "") if part.strip()]
    chosen: list[str] = []
    total = 0
    for paragraph in paragraphs:
        if chosen and total + len(paragraph) > limit:
            break
        chosen.append(paragraph)
        total += len(paragraph)
    return "\n\n".join(chosen)


def market_label(name: str) -> str:
    return MARKET_NAMES.get(name, name)


def first_sentence(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    cleaned = re.sub(
        r"(?<=[가-힣]) (?=(?:까지|에서|으로|에게|와|과|은|는|이|가|을|를|도|로|의)(?:\s|[.]))",
        "",
        cleaned,
    )
    found = re.search(r".+?다\.", cleaned)
    return found.group(0) if found else cleaned


def summarize(body: str) -> str:
    """The lead paragraph. The rest of the story stays off the page."""
    paragraphs = [re.sub(r"\s+", " ", part).strip() for part in re.split(r"\n\s*\n", body or "") if part.strip()]
    return paragraphs[0] if paragraphs else ""


QUOTE_NAMES = ("KOSPI", "Nikkei", "CSI 300", "Bitcoin", "Gold", "PAXG")


def load_quote_notes(root: Path, day: str) -> list[dict]:
    path = root / "data" / "notes" / "quotes" / f"{day}.json"
    if not day or not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [row for row in data.get("quotes") or [] if row.get("name")]


def merge_quotes(found: list[dict], noted: list[dict]) -> list[dict]:
    """Notes are the closing print and win. The letter fills names still missing."""
    by_name: dict[str, dict] = {}
    for row in found:
        name = row.get("name")
        if name:
            by_name[name] = {"name": name, "value": row.get("value") or "", "change": row.get("change") or ""}
    for row in noted:
        name = row.get("name")
        if name:
            by_name[name] = {"name": name, "value": row.get("value") or "", "change": row.get("change") or ""}
    return [by_name[name] for name in QUOTE_NAMES if name in by_name]


def _apply_quote_notes(days: dict[str, dict], root: Path) -> None:
    for day_key, day in days.items():
        found = ((day.get("daily") or {}).get("quotes")) or []
        merged = merge_quotes(found, load_quote_notes(root, day_key))
        if not merged:
            continue
        if day.get("daily") is not None:
            day["daily"]["quotes"] = merged
        else:
            day["quotes"] = merged
        notes = {row["name"]: row for row in load_quote_notes(root, day_key)}
        for row in ((day.get("morning") or {}).get("markets") or []):
            note = notes.get(market_label(row.get("name") or ""))
            if note and note.get("value"):
                row["value"] = note["value"]
                if note.get("change"):
                    row["change"] = note["change"]


def load_markets_notes(root: Path, day: str) -> dict[str, list[str]]:
    path = root / "data" / "notes" / "markets_daily" / f"{day}.json"
    if not day or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    found: dict[str, list[str]] = {}
    for section in data.get("sections") or []:
        heading = str(section.get("heading") or "")
        figures = [str(line).strip() for line in section.get("figures") or [] if str(line).strip()]
        if heading and figures:
            found[heading] = figures
    return found


def daily_view(row: dict, root: Path | None = None) -> dict:
    day = str(row.get("date") or "")
    full = bool(day) and date.fromisoformat(day) >= FULL_STORY_FROM
    captions = load_markets_notes(root or ROOT, day) if full else {}
    notes = []
    for section in row.get("sections") or []:
        heading = section.get("heading") or ""
        if not heading or _skipped(heading):
            continue
        if full:
            paragraphs = [part.strip() for part in (section.get("body") or "").split("\n\n") if part.strip()]
            notes.append(
                {
                    "heading": heading,
                    "paragraphs": _with_figures(paragraphs, section.get("figures") or [], captions.get(heading) or []),
                }
            )
        else:
            notes.append({"heading": heading, "summary": commentary_summary(section.get("body") or "")})
    view = {"headline": row.get("headline") or "", "sections": [note["heading"] for note in notes]}
    if row.get("quotes"):
        view["quotes"] = row["quotes"]
    if not day or date.fromisoformat(day) < LAYOUT_FROM:
        return view
    five_body = next(
        (
            section.get("body") or ""
            for section in row.get("sections") or []
            if _skipped(section.get("heading") or "") and (section.get("heading") or "").casefold().startswith("five things")
        ),
        "",
    )
    view["five"] = five_lines(five_body)
    view["commentary"] = notes
    return view


def _load_days() -> dict[str, dict]:
    extracted = ROOT / "data" / "extracted"
    days: dict[str, dict] = {}
    for path in extracted.glob("*/*/*.json"):
        row = json.loads(path.read_text(encoding="utf-8"))
        day = days.setdefault(
            row["date"],
            {"date": row["date"], "morning": None, "daily": None, "column": None, "authers": None, "crypto": None},
        )
        if row["series"] == "morning5":
            day["morning"] = morning_view(row)
        elif row["series"] == "markets_daily":
            day["daily"] = daily_view(row)
        elif row["series"] == "money_stuff":
            column = column_view(row)
            if column:
                day["column"] = column
        elif row["series"] == "authers":
            column = column_view(row, series="authers")
            if column:
                day["authers"] = column
        elif row["series"] == "crypto":
            column = column_view(row, series="crypto")
            if column:
                day["crypto"] = column
    notes = ROOT / "data" / "notes" / "quotes"
    if notes.is_dir():
        for path in notes.glob("*.json"):
            days.setdefault(
                path.stem,
                {"date": path.stem, "morning": None, "daily": None, "column": None, "authers": None, "crypto": None},
            )
    _apply_quote_notes(days, ROOT)
    return days


def load_morning_notes(root: Path, day: str) -> dict[int, list[str]]:
    path = root / "data" / "notes" / "morning5" / f"{day}.json"
    if not day or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    found: dict[int, list[str]] = {}
    for item in data.get("items") or []:
        number = item.get("n")
        figures = [str(line).strip() for line in item.get("figures") or [] if str(line).strip()]
        if isinstance(number, int) and figures:
            found[number] = figures
    return found


def morning_view(row: dict, root: Path | None = None) -> dict:
    day = str(row.get("date") or "")
    full = bool(day) and date.fromisoformat(day) >= FULL_STORY_FROM
    notes = load_morning_notes(root or ROOT, day) if full else {}
    items = []
    for item in row.get("items") or []:
        headline = item.get("headline") or ""
        paragraphs = [part.strip() for part in (item.get("body") or "").split("\n\n") if part.strip()]
        if not headline or not paragraphs:
            continue
        number = item.get("n")
        if full:
            captions = notes.get(number, []) if isinstance(number, int) else []
            shown = _with_figures(paragraphs, item.get("figures") or [], captions)
            items.append({"n": number, "headline": headline, "paragraphs": shown})
        else:
            items.append({"n": number, "headline": headline, "summary": summarize(item.get("body") or "")})
    return {
        "hook": row.get("hook") or "",
        "line": first_sentence(row.get("lead") or ""),
        "markets": [
            {**market, "name": market_label(market.get("name") or "")}
            for market in row.get("markets") or []
        ],
        "items": items,
    }


def load_section_notes(root: Path, day: str, series: str = "money_stuff") -> dict[str, dict]:
    if not day:
        return {}
    path = root / "data" / "notes" / series / f"{day}.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    found: dict[str, dict] = {}
    for section in data.get("sections") or []:
        heading = str(section.get("heading") or "")
        if not heading:
            continue
        summary = str(section.get("summary") or "").strip()
        figures = [str(line).strip() for line in section.get("figures") or [] if str(line).strip()]
        if summary or figures:
            found[heading] = {"summary": summary, "figures": figures}
    return found


def _with_figures(paragraphs: list[str], slots: list[dict], captions: list[str]) -> list:
    if not slots or not captions:
        return paragraphs
    grouped: dict[int, list[str]] = {}
    for slot, caption in zip(slots, captions):
        after = slot.get("after")
        if isinstance(after, int):
            grouped.setdefault(after, []).append(caption)
    rendered: list = [{"figure": caption} for caption in grouped.get(-1, [])]
    for index, paragraph in enumerate(paragraphs):
        rendered.append(paragraph)
        rendered.extend({"figure": caption} for caption in grouped.get(index, []))
    return rendered


def column_view(row: dict, root: Path | None = None, series: str = "money_stuff") -> dict | None:
    notes = load_section_notes(root or ROOT, str(row.get("date") or ""), series)
    sections = []
    for section in row.get("sections") or []:
        heading = section.get("heading") or ""
        paragraphs = [part.strip() for part in (section.get("body") or "").split("\n\n") if part.strip()]
        if not heading or not paragraphs:
            continue
        note = notes.get(heading) or {}
        item = {
            "heading": heading,
            "paragraphs": _with_figures(paragraphs, section.get("figures") or [], note.get("figures") or []),
        }
        if note.get("summary"):
            item["summary"] = note["summary"]
        sections.append(item)
    if not sections:
        return None
    return {"title": row.get("title") or row.get("subject") or "", "sections": sections}


def _mentions(alias: str, text: str) -> bool:
    folded = text.casefold()
    if LATIN_ALIAS.fullmatch(alias):
        return re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", folded) is not None
    return alias.casefold() in folded.replace(" ", "")


def _headlines(day: dict) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    morning = day.get("morning") or {}
    if morning.get("hook"):
        rows.append(("아침", morning["hook"]))
    for item in morning.get("items") or []:
        rows.append(("아침", item["headline"]))
    daily = day.get("daily") or {}
    if daily.get("headline"):
        rows.append(("데일리", daily["headline"]))
    for heading in daily.get("sections") or []:
        rows.append(("데일리", heading))
    return rows


def narrative_for(name: str, hits: list[dict]) -> str:
    """Flow for the days still inside this review."""
    text, _needles = review(name, {hit["date"] for hit in hits})
    return text


def _take(dates: set[str], specs: list[tuple]) -> tuple[list[str], list[tuple[str, tuple[str, ...]]]]:
    lines: list[str] = []
    needles: list[tuple[str, tuple[str, ...]]] = []
    for need, line, marks in specs:
        if dates & set(need):
            lines.append(line)
            needles.extend(marks)
    return lines, needles


def review(name: str, dates: set[str]) -> tuple[str, list[tuple[str, tuple[str, ...]]]]:
    if name == "Macro":
        return _macro(dates)
    if name == "Geopolitics":
        return _geopolitics(dates)
    if name == "Tech":
        return _tech(dates)
    return "", []


def _macro(dates: set[str]) -> tuple[str, list]:
    early, early_marks = _take(dates, [
        ({"2026-10-01"}, "TS롬바드는 미국 10년물 8%를 경고했다. 근원 PCE 상승률은 예상을 밑돌았다.", [("2026-10-01", ("8%", "PCE"))]),
        ({"2026-10-02"}, "영국 30년물은 6%를 넘었다. 6% 돌파는 G7에서 유로존 위기 이후 처음이다.", [("2026-10-02", ("6%",))]),
        ({"2026-10-06"}, "BMO는 미국 부채의 덫을 경고하며 30년물이 이달 6%에 갈 수 있다고 봤다.", [("2026-10-06", ("부채의 덫",))]),
        ({"2026-10-07"}, "르펜은 프랑스 디폴트를 경고하며 ECB 개입을 촉구했다.", [("2026-10-07", ("디폴트",))]),
        ({"2026-10-08"}, "연준 9월 의사록은 금리 인상에 매파적 공감대를 남겼다.", [("2026-10-08", ("의사록",))]),
        ({"2026-10-12"}, "프랑스 국채는 이탈리아 국채보다 위험하다는 비교가 나왔다.", [("2026-10-12", ("이탈리아보다",))]),
        ({"2026-10-14"}, "윌리엄스는 올해 한 차례 추가 인상을 말했고, 내년 인상은 불필요하다고 봤다.", [("2026-10-14", ("윌리엄스",))]),
        ({"2026-10-15"}, "9월 CPI는 0.6% 올랐다.", [("2026-10-15", ("CPI",))]),
    ])
    late, late_marks = _macro_late(dates)
    if not early and not late:
        return "변화없음.", []
    parts = []
    if early:
        parts.append(" ".join(early))
    parts.extend(late)
    return "\n\n".join(parts), early_marks + late_marks


def _macro_late(dates: set[str]) -> tuple[list[str], list]:
    paragraphs: list[str] = []
    marks: list[tuple[str, tuple[str, ...]]] = []
    if "2026-10-19" in dates:
        paragraphs.append(
            "미국 2026회계연도 재정적자는 전년보다 12% 늘어 1.99조 달러가 됐다. "
            "4년 연속 2조 달러 안팎이라 국내총생산의 약 6%이고, 순이자비용은 1.05조 달러까지 늘어 사상 최대다."
        )
        marks.append(("2026-10-19", ("재정적자",)))
    france: list[str] = []
    if "2026-10-20" in dates:
        france.append(
            "프랑스에서는 생활비 시위가 커졌고, 프랑스 10년물 금리는 독일 10년물보다 8bp 높아져 146bp까지 벌어졌다. "
            "CAC40은 장중 1.7% 내렸다."
        )
        marks.append(("2026-10-20", ("프랑스 시위",)))
    if "2026-10-21" in dates:
        france.append(
            "20일에는 프랑스와 독일의 10년물 금리차가 150bp를 넘겨 마감했다. "
            "CTA는 바클레이스 집계대로 프랑스 주식을 줄였고, CAC40 숏을 미국과 유럽에서 가장 크게 쌓았다. "
            "프랭클린템플턴은 프랑스 국채 매도가 유로존 부채위기 2.0으로 번질 수 있다고 경고했다."
        )
        marks.append(("2026-10-21", ("CAC40", "프랭클린")))
    if "2026-10-22" in dates:
        also = "도" if dates & {"2026-10-20", "2026-10-21"} else ""
        france.append(
            "프랑스 10년물 금리는 2002년 이후 처음 5%를 넘었고, "
            f"독일 10년물과의 금리차{also} 159.4bp까지 벌어져 15년 만에 가장 넓어졌다. "
            "그래서 미국 기업과 유럽 기업은 10월 부채 발행을 50억 달러 넘게 미뤘다."
        )
        marks.append(("2026-10-22", ("5%", "부채발행", "금리 급등")))
    if "2026-10-23" in dates:
        further = "더 " if "2026-10-22" in dates else ""
        france.append(
            f"금리차는 하루 만에 19bp {further}벌어져 178bp가 됐고, 2011년 말 이후 가장 높은 수준이다. "
            "그리고 프랑스 국채 약세는 이탈리아 국채로 번지기 시작했고, CAC40도 1% 넘게 내렸다."
        )
        marks.append(("2026-10-23", ("伊로", "佛국채")))
    if france:
        paragraphs.append(" ".join(france))
    return paragraphs, marks


def _geopolitics(dates: set[str]) -> tuple[str, list]:
    early: list[str] = []
    late: list[str] = []
    marks: list[tuple[str, tuple[str, ...]]] = []
    if "2026-10-02" in dates:
        early.append("미국은 이란 인근에 항모를 더 보낼 수 있다고 전했고, 트럼프는 중간선거 이후 폭격 재개 가능성도 열어 뒀다.")
        marks.append(("2026-10-02", ("항모",)))
    if "2026-10-06" in dates:
        early.append("아람코는 글로벌 원유 재고가 전쟁 전 100억 배럴에서 60억 배럴 아래로 줄었고, 바로 쓸 수 있는 물량은 약 10%라고 했다.")
        marks.append(("2026-10-06", ("비축",)))
    if "2026-10-12" in dates:
        early.append("사우디 리야드 공항이 피격된 날, 트럼프와 푸틴은 10월 1350만 배럴의 러시아산 디젤을 미국에 공급하기로 했다.")
        marks.append(("2026-10-12", ("공항", "디젤")))
    if "2026-10-13" in dates:
        early.append("러시아와 우크라이나의 에너지 휴전은 흔들렸고, 브렌트유는 장중 2% 넘게 올라 107달러를 넘었다.")
        marks.append(("2026-10-13", ("에너지 휴전",)))
    if "2026-10-14" in dates:
        early.append("이란은 호르무즈 통과 선박 공격을 늘렸고, 사우디아람코 다란 본사는 후티 미사일에 맞았다.")
        marks.append(("2026-10-14", ("호르무즈",)))
    if "2026-10-15" in dates:
        early.append("브렌트유는 106달러를 웃돌았고, 피격된 화물선 한 척은 침몰했다.")
        marks.append(("2026-10-15", ("유가 상승",)))
    if "2026-10-19" in dates:
        late.append("브렌트유는 16일 장중 3.9% 올라 5월 이후 처음 110달러를 찍었다. 올해 유가는 70% 넘게 올랐고, 유럽 디젤 선물은 두 배 넘게 뛰었다. 유라시아그룹은 확전 가능성을 35%에서 65%로 높였다.")
        marks.append(("2026-10-19", ("110",)))
    if "2026-10-20" in dates:
        late.append("메르츠 독일 총리는 유럽이 러시아 위협을 과소평가한다고 말했고, 푸틴이 우크라이나 영토를 넘어 유럽 정치 질서까지 흔들려 한다고 경고했다.")
        marks.append(("2026-10-20", ("메르츠",)))
    if "2026-10-22" in dates:
        late.append("푸틴은 11월 초 미국, 우크라이나와 3자 협상을 제안했고, 억류된 미국인 교사 스티븐 허버드를 석방했다. 우크라이나와 직접 만나겠다는 신호는 아직 없었다.")
        marks.append(("2026-10-22", ("3자협상",)))
    if "2026-10-23" in dates:
        if "2026-10-22" in dates:
            late.append("그래서 협상 제안은 유가 강세를 되돌리지 못했다.")
        late.append("미국은 사우디 주재 외교관과 가족에게 철수 명령을 내렸고, 사우디아람코는 다란 본사 경보 뒤 직원을 대피시켰다. 아람코 시설과 사우디 동부 공항 공격으로 최소 4명이 숨졌고, 브렌트유는 장중 4% 넘게 올라 113달러를 넘었다.")
        marks.append(("2026-10-23", ("아람코 대피", "외교관")))
    paragraphs = [block for block in (" ".join(early), " ".join(late)) if block]
    if not paragraphs:
        return "변화없음.", []
    return "\n\n".join(paragraphs), marks


def _tech(dates: set[str]) -> tuple[str, list]:
    high: list[str] = []
    crash: list[str] = []
    late: list[str] = []
    marks: list[tuple[str, tuple[str, ...]]] = []
    if dates & {"2026-10-06", "2026-10-07"}:
        high.append("엔비디아 주가는 사상 최고였고, 시가총액은 6조 달러 돌파를 앞두고 있었다.")
        marks.extend([("2026-10-06", ("Nvidia", "6조")), ("2026-10-07", ("6조", "엔비디아"))])
    if "2026-10-08" in dates:
        high.append("스페이스X는 엔비디아 칩을 사려고 400억 달러 조달을 추진했고, 5년물 CDS는 16.7bp 오른 197.6bp까지 뛰었다.")
        marks.append(("2026-10-08", ("스페이스X", "CDS")))
    if "2026-10-12" in dates:
        high.append("오픈AI는 연말 연환산 매출이 700억 달러를 넘길 수 있다고 전망했다.")
        marks.append(("2026-10-12", ("오픈AI", "700억")))
    if "2026-10-13" in dates:
        high.append("메타는 뮤즈 원더를 공개했고, 주가는 장중 4.7% 올랐다.")
        marks.append(("2026-10-13", ("뮤즈",)))
    if "2026-10-14" in dates:
        crash.append("AI 투자에서는 균열이 나왔다. JP모간과 골드만삭스는 볼타 인프라스트럭처 대출을 제한했고, 퍼머스그리드 IPO도 무산됐다.")
        marks.append(("2026-10-14", ("균열",)))
    if "2026-10-15" in dates:
        crash.append("반도체주는 엿새째 내렸다. 필라델피아 반도체지수는 4.3% 빠져 6거래일 낙폭이 11%를 넘었고, 시가총액은 1조 달러 넘게 줄었다. 코어위브 2032년 채권은 달러당 80센트 아래로 내려 부실 구간에 들어갔고, CEO는 시장이 비이성적이라고 했다.")
        marks.append(("2026-10-15", ("6일째", "부실", "yikes")))
    if "2026-10-19" in dates:
        late.append("코어위브 부채 우려로 기술주가 밀렸고, 필라델피아 반도체지수는 8거래일 연속 내려 2008년 이후 가장 긴 하락이 됐다. 나스닥 100은 2.5% 내렸다. 중국은 대규모언어모델과 반도체 설계를 포함한 23개 AI 기술에 수출통제를 추진했다.")
        marks.append(("2026-10-19", ("코어위브", "수출통제")))
    if "2026-10-20" in dates:
        late.append("반도체주는 반등했고, 나스닥 100은 1.2% 올랐다. JP모간은 코어위브 부채 우려가 과도하다고 봤지만, 코어위브 주가는 지난주 20% 넘게 내린 뒤 반등 시도도 약세로 마감했다. 미국은 연방기관의 딥시크 사용을 금지했다.")
        marks.append(("2026-10-20", ("JP모간", "반도체 반등", "딥시크")))
    if "2026-10-21" in dates:
        late.append("엘리스는 상장 첫날 32% 내렸고, 퍼머스그리드는 300억 달러 IPO를 철회했다.")
        marks.append(("2026-10-21", ("옥석", "IPO")))
    if "2026-10-22" in dates:
        late.append("스페이스X는 실적 호조에 7.8% 올랐고, 트레이드네이션은 반도체 매도세가 최악의 국면을 지났을 수 있다고 봤다.")
        marks.append(("2026-10-22", ("스페이스X", "SpaceX")))
    if "2026-10-23" in dates:
        turn = "그런데 " if high or crash or late else ""
        late.append(f"{turn}나스닥 100은 2.9% 내렸고, 필라델피아 반도체지수는 6.7% 내렸다. 메타는 실적이 예상을 넘었는데도 자본지출 전망을 높이면서 7% 내렸다. 블랙스톤은 AI 수요가 폭발적이라 버블이 아니라고 했다. 알리바바는 중국 품질 규제에 6.1% 내렸다.")
        marks.append(("2026-10-23", ("블랙스톤", "알리바바", "나스닥 급락")))
    paragraphs = [block for block in (" ".join(high), " ".join(crash), " ".join(late)) if block]
    if not paragraphs:
        return "변화없음.", []
    return "\n\n".join(paragraphs), marks


def themes_for(days: dict[str, dict], start: date, end: date) -> list[dict]:
    grouped: dict[str, list[dict]] = {name: [] for name, _ in THEMES}
    seen: dict[str, set[tuple[str, str]]] = {name: set() for name, _ in THEMES}
    for day_key in sorted(days):
        current = date.fromisoformat(day_key)
        if current < start or current > end:
            continue
        for series, headline in _headlines(days[day_key]):
            for name, aliases in THEMES:
                if not any(_mentions(alias, headline) for alias in aliases):
                    continue
                key = (day_key, headline)
                if key in seen[name]:
                    continue
                seen[name].add(key)
                grouped[name].append({"date": day_key, "series": series, "headline": headline})
    ranked = []
    for name, _aliases in THEMES:
        hits = grouped[name]
        distinct = sorted({hit["date"] for hit in hits})
        text, needles = review(name, set(distinct))
        for hit in hits:
            hit["cited"] = any(
                hit["date"] == day and any(token in hit["headline"] for token in tokens)
                for day, tokens in needles
            )
        ranked.append(
            {
                "name": name,
                "days": len(distinct),
                "narrative": text,
                "hits": sorted(hits, key=lambda hit: hit["date"], reverse=True),
            }
        )
    return ranked


def recent_dates(dates: list[str], end: date) -> list[str]:
    """Day chips stay within the latest month. Older letters stay on disk."""
    start = end - timedelta(days=30)
    return [day for day in dates if start <= date.fromisoformat(day) <= end]


def _quote(day: dict | None, label: str) -> dict | None:
    morning = (day or {}).get("morning") or {}
    for row in morning.get("markets") or []:
        if market_label(row.get("name") or "") == label:
            return {"value": row.get("value") or "", "change": row.get("change") or ""}
    return None


# Weekend review. A topic needs two mentions in the Mon–Fri week, then the busiest five stay.
TOPIC_SPECS = (
    {"name": "금리", "metric": "US 10Y", "aliases": ("금리", "연준", "국채", "10년물", "cpi", "인플레", "물가", "ecb", "boe", "treasury", "treasuries", "fed")},
    {"name": "이란", "metric": "Brent", "aliases": ("이란", "유가", "브렌트", "brent", "원유")},
    {"name": "엔비디아", "metric": "Nasdaq 100", "aliases": ("엔비디아", "nvidia", "젠슨", "jensen")},
    {"name": "앤트로픽", "metric": None, "aliases": ("앤트로픽", "anthropic")},
    {"name": "우크라이나", "metric": None, "aliases": ("우크라", "우크라이나", "푸틴", "putin")},
    {"name": "고용", "metric": None, "aliases": ("고용", "실업", "payroll")},
    {"name": "스페이스X", "metric": None, "aliases": ("스페이스x", "spacex")},
    {"name": "코어위브", "metric": None, "aliases": ("코어위브", "coreweave")},
)
TOPIC_MIN = 2
TOPIC_LIMIT = 5


def _short_source(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    return re.split(r"(?<=[.!?])\s", cleaned, maxsplit=1)[0]


def _topic_lines(day: dict) -> list[tuple[str, str, bool]]:
    rows: list[tuple[str, str, bool]] = []
    morning = (day or {}).get("morning") or {}
    for item in morning.get("items") or []:
        headline = item.get("headline") or ""
        if headline:
            rows.append(("오전", headline, True))
    for line in ((day or {}).get("daily") or {}).get("five") or []:
        if line and line.strip():
            rows.append(("오후", line, False))
    return rows


def weekday_week(day: date) -> tuple[date, date, list[str]]:
    """Monday–Friday of the calendar week that holds this day."""
    monday = day - timedelta(days=day.weekday())
    friday = monday + timedelta(days=4)
    span = [(monday + timedelta(days=offset)).isoformat() for offset in range(5)]
    return monday, friday, span


def review_friday(day: date) -> date:
    """Weekly is the weekend edition. It stays on the previous week until Saturday."""
    _monday, friday, _span = weekday_week(day)
    if day.weekday() <= 4:
        friday -= timedelta(days=7)
    return friday


def issues_for(days: dict[str, dict], start: date, end: date) -> list[dict]:
    span: list[str] = []
    current = start
    while current <= end:
        if current.weekday() < 5:
            span.append(current.isoformat())
        current += timedelta(days=1)
    found = []
    for index, spec in enumerate(TOPIC_SPECS):
        hits = []
        cells: dict[str, str] = {}
        for day_key in span:
            for series, text, as_cell in _topic_lines(days.get(day_key) or {}):
                if not any(_mentions(alias, text) for alias in spec["aliases"]):
                    continue
                hits.append({"date": day_key, "series": series, "headline": _short_source(text)})
                if as_cell and day_key not in cells:
                    cells[day_key] = text
        if len(hits) < TOPIC_MIN:
            continue
        issue = {
            "name": spec["name"],
            "days": len({hit["date"] for hit in hits}),
            "mentions": len(hits),
            "cells": cells,
            "hits": hits,
            "_order": index,
        }
        points = {}
        if spec.get("metric"):
            for day_key in span:
                quote = _quote(days.get(day_key), spec["metric"])
                if quote:
                    points[day_key] = quote
        if points:
            issue["metric"] = {"name": spec["metric"], "points": points}
        found.append(issue)
    found.sort(key=lambda item: (-item["mentions"], item["_order"]))
    for item in found:
        item.pop("_order", None)
    return found[:TOPIC_LIMIT]


WEEK_QUOTE_ORDER = (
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


def _quote_levels(day: dict | None) -> dict[str, str]:
    levels: dict[str, str] = {}
    for row in ((day or {}).get("morning") or {}).get("markets") or []:
        name = market_label(row.get("name") or "")
        if name and row.get("value"):
            levels[name] = row["value"]
    extra = ((day or {}).get("daily") or {}).get("quotes") or (day or {}).get("quotes") or []
    for row in extra:
        if row.get("name") and row.get("value"):
            levels[row["name"]] = row["value"]
    return levels


def _parse_level(value: str) -> float | None:
    cleaned = str(value or "").replace("₩", "").replace("$", "").replace("%", "").replace(",", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def _week_change(name: str, old: str, new: str) -> str:
    start = _parse_level(old)
    end = _parse_level(new)
    if start is None or end is None or start == 0:
        return ""
    if name == "US 10Y":
        return f"{end - start:+.2f}"
    return f"{(end - start) / start * 100:+.1f}%"


def closes_ready(friday: date, now: datetime) -> bool:
    """Nasdaq, bitcoin, and gold closes are all in by 09:00 KST Saturday."""
    ready = datetime.combine(friday + timedelta(days=1), SATURDAY_CLOSE_AT, tzinfo=KST)
    current = now.astimezone(KST) if now.tzinfo else now.replace(tzinfo=KST)
    return current >= ready


def _comma_price(value: float) -> str:
    return f"{value:,.2f}"


def _dollar_price(value: float) -> str:
    return f"${value:,.2f}"


def _yahoo_friday_closes(friday: date) -> dict[str, str]:
    start = int(datetime(friday.year, friday.month, friday.day, tzinfo=ZoneInfo("UTC")).timestamp()) - 86400
    found: dict[str, str] = {}
    for name, symbol in YAHOO_FRIDAY_CLOSES.items():
        url = (
            "https://query1.finance.yahoo.com/v8/finance/chart/"
            f"{urllib.parse.quote(symbol)}?period1={start}&period2={start + 3 * 86400}&interval=1d"
        )
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode())
        except (OSError, json.JSONDecodeError, ValueError):
            continue
        result = ((payload.get("chart") or {}).get("result") or [None])[0] or {}
        stamps = result.get("timestamp") or []
        closes = ((result.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
        for stamp, close in zip(stamps, closes):
            if close is None:
                continue
            if datetime.fromtimestamp(stamp, ET).date() != friday:
                continue
            found[name] = _comma_price(float(close))
    return found


def _binance_friday_closes(friday: date, now: datetime) -> dict[str, str]:
    start = int(datetime(friday.year, friday.month, friday.day, tzinfo=ZoneInfo("UTC")).timestamp() * 1000)
    found: dict[str, str] = {}
    current = now.astimezone(ZoneInfo("UTC"))
    for name, symbol in BINANCE_FRIDAY_CLOSES.items():
        url = (
            "https://api.binance.com/api/v3/klines"
            f"?symbol={symbol}&interval=1d&startTime={start}&endTime={start + 2 * 86400 * 1000}&limit=3"
        )
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                rows = json.loads(response.read().decode())
        except (OSError, json.JSONDecodeError, ValueError):
            continue
        for row in rows:
            opened = datetime.fromtimestamp(row[0] / 1000, ZoneInfo("UTC")).date()
            closed = datetime.fromtimestamp(row[6] / 1000, ZoneInfo("UTC"))
            if opened != friday or closed > current:
                continue
            found[name] = _dollar_price(float(row[4]))
    return found


def official_friday_closes(friday: date, now: datetime | None = None) -> dict[str, str]:
    """Saturday-morning closes. Empty until 09:00 KST, when bitcoin and gold join Nasdaq."""
    current = now or datetime.now(KST)
    if not closes_ready(friday, current):
        return {}
    found = _yahoo_friday_closes(friday)
    found.update(_binance_friday_closes(friday, current))
    return found


def week_quotes(
    days: dict[str, dict],
    monday: date,
    friday: date,
    base: dict | None = None,
    end: dict | None = None,
) -> list[dict]:
    """Friday close against the previous Friday. Later closes replace the letter print."""
    start = _quote_levels(days.get((monday - timedelta(days=3)).isoformat()))
    for name, value in (base or {}).items():
        if value:
            start[name] = value
    end_levels: dict[str, str] = {}
    current = monday
    while current <= friday:
        end_levels.update(_quote_levels(days.get(current.isoformat())))
        current += timedelta(days=1)
    for name, value in (end or {}).items():
        if value:
            end_levels[name] = value
    rows = []
    for name in WEEK_QUOTE_ORDER:
        if name not in start or name not in end_levels:
            continue
        rows.append(
            {"name": name, "value": end_levels[name], "change": _week_change(name, start[name], end_levels[name])}
        )
    return rows


def load_week_note(root: Path, friday: str) -> dict:
    path = root / "data" / "notes" / "weeks" / f"{friday}.json"
    if not friday or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _week_moves(note: dict, quotes: list[dict]) -> list[dict]:
    by_name = {row["name"]: row for row in quotes}
    moves = []
    for move in note.get("moves") or []:
        quote = by_name.get(move.get("quote") or "")
        moves.append(
            {
                "name": move.get("name") or (quote or {}).get("name") or "",
                "change": (quote or {}).get("change") or "",
                "line": move.get("line") or "",
                "hits": move.get("hits") or [],
            }
        )
    return moves


def week_windows(
    days: dict[str, dict],
    ends: list[str],
    root: Path | None = None,
    close_for=None,
) -> dict[str, dict]:
    """One Mon–Fri week per clicked day. A noted week adds the tape and the stories."""
    root = ROOT if root is None else root
    close_for = close_for or (lambda _friday: {})
    windows = {}
    for day_key in ends:
        monday, friday, span = weekday_week(date.fromisoformat(day_key))
        note = load_week_note(root, friday.isoformat())
        noted = bool(note.get("lead") or note.get("moves"))
        base = dict(note.get("base") or {})
        end_closes = close_for(friday) or {}
        if noted or end_closes:
            base.update(close_for(monday - timedelta(days=3)) or {})
        quotes = week_quotes(days, monday, friday, base, end_closes)
        window = {
            "start": monday.isoformat(),
            "end": friday.isoformat(),
            "span": span,
            "issues": issues_for(days, monday, friday),
        }
        if quotes and (noted or len(quotes) == len(WEEK_QUOTE_ORDER)):
            window["quotes"] = quotes
        if note.get("lead"):
            window["lead"] = note["lead"]
        moves = _week_moves(note, quotes)
        if noted and moves:
            window["moves"] = moves
        windows[day_key] = window
    return windows


def build_payload(today: date | None = None) -> dict:
    days = _load_days()
    if not days:
        raise SystemExit("저장된 추출본이 없습니다.")
    today = today or date.today()
    letter_days = [
        day
        for day, row in days.items()
        if row.get("morning") or row.get("daily") or row.get("column") or row.get("authers") or row.get("crypto")
    ]
    latest = date.fromisoformat(max(letter_days))
    window_end = min(today, latest)
    dates = recent_dates(sorted(letter_days, reverse=True), window_end)
    shown = {day: days[day] for day in dates}
    friday = review_friday(today)
    ends = list(dict.fromkeys([*dates, friday.isoformat()]))
    now = datetime.now(KST)
    cached: dict[date, dict[str, str]] = {}

    def close_for(day: date) -> dict[str, str]:
        if day not in cached:
            cached[day] = official_friday_closes(day, now)
        return cached[day]

    return {
        "today": today.isoformat(),
        "week": friday.isoformat(),
        "dates": dates,
        "days": shown,
        "weeks": week_windows(days, ends, close_for=close_for),
    }


def weekday_label(day: str) -> str:
    return WEEKDAYS[date.fromisoformat(day).weekday()]


def write_preview(target: Path | None = None) -> Path:
    try:
        from app.closes import refresh_quote_notes

        refresh_quote_notes(ROOT)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    payload = build_payload()
    payload["weekdays"] = {day: weekday_label(day) for day in payload["dates"]}
    target = target or ROOT / "docs" / "index.html"
    template = (ROOT / "templates" / "preview.html").read_text(encoding="utf-8")
    html = template.replace("/*__DATA__*/ null", json.dumps(payload, ensure_ascii=False))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")
    return target


if __name__ == "__main__":
    print(write_preview())
