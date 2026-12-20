from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.preview import _apply_quote_notes, closes_ready, column_view, commentary_summary, daily_view, first_sentence, issues_for, load_quote_notes, market_label, merge_quotes, morning_view, narrative_for, recent_dates, review_friday, summarize, themes_for, week_quotes, week_windows

def test_column_view_keeps_titled_sections(tmp_path):
    assert column_view({"title": "Alpha Never Sleeps", "sections": []}, root=tmp_path) is None
    view = column_view(
        {
            "title": "You Don’t Have to Vote Your Stock",
            "sections": [{"heading": "Proxy non-voting", "body": "One.\n\nTwo."}],
        },
        root=tmp_path,
    )
    assert view["title"] == "You Don’t Have to Vote Your Stock"
    assert view["sections"] == [{"heading": "Proxy non-voting", "paragraphs": ["One.", "Two."]}]
    folder = tmp_path / "data" / "ko" / "money_stuff"
    folder.mkdir(parents=True)
    (folder / "2026-12-04.json").write_text('{"sections":[{"heading":"Proxy non-voting","paragraphs":["하나.","둘."]}]}', encoding="utf-8")
    original = column_view(
        {
            "date": "2026-12-04",
            "title": "You Don’t Have to Vote Your Stock",
            "sections": [{"heading": "Proxy non-voting", "body": "One.\n\nTwo."}],
        },
        root=tmp_path,
    )
    assert original["sections"][0]["paragraphs"] == ["One.", "Two."]
    assert "summary" not in original["sections"][0]
    noted = tmp_path / "data" / "notes" / "money_stuff"
    noted.mkdir(parents=True)
    (noted / "2026-12-08.json").write_text(
        '{"sections":[{"heading":"23/5","summary":"하루 23시간 거래다."}]}',
        encoding="utf-8",
    )
    with_note = column_view(
        {
            "date": "2026-12-08",
            "title": "The Stock Market Is Open Late Now",
            "sections": [{"heading": "23/5", "body": "One.\n\nTwo."}],
        },
        root=tmp_path,
    )
    assert with_note["sections"][0]["summary"] == "하루 23시간 거래다."
    assert with_note["sections"][0]["paragraphs"] == ["One.", "Two."]
    figures = tmp_path / "data" / "notes" / "authers"
    figures.mkdir(parents=True)
    (figures / "2026-12-08.json").write_text(
        '{"sections":[{"heading":"King Dollar","figures":["The dollar index is back above 103."]}]}',
        encoding="utf-8",
    )
    with_figure = column_view(
        {
            "date": "2026-12-08",
            "title": "American exceptionalism is showing some cracks",
            "sections": [
                {
                    "heading": "King Dollar",
                    "body": "The dollar has surged.\n\nYields stayed high.",
                    "figures": [{"after": 0}],
                }
            ],
        },
        root=tmp_path,
        series="authers",
    )
    assert with_figure["sections"][0]["paragraphs"] == [
        "The dollar has surged.",
        {"figure": "The dollar index is back above 103."},
        "Yields stayed high.",
    ]


def test_commentary_summary_stops_near_ten_lines():
    paragraphs = ["A" * 400, "B" * 400, "C" * 400]
    summary = commentary_summary("\n\n".join(paragraphs))
    assert summary == "\n\n".join(paragraphs[:2])


def test_market_cards_use_english_names():
    assert market_label("나스닥 100 지수") == "Nasdaq 100"
    assert market_label("美 국채 10년물 금리") == "US 10Y"
    assert market_label("달러-원 환율") == "USD/KRW"
    assert market_label("블룸버그 달러 지수") == "Bloomberg Dollar"
    assert market_label("브렌트 원유 선물") == "Brent"
    assert market_label("S&P 500 지수") == "S&P 500"


def test_day_headline_is_the_first_sentence_of_the_lead():
    lead = "인공지능 우려와 중동 긴장이 겹치며 뉴욕증시가 급락했다. 나스닥은 2.9% 내렸다.\n\n유가가 올랐다."
    assert first_sentence(lead) == "인공지능 우려와 중동 긴장이 겹치며 뉴욕증시가 급락했다."
    spaced = "중동 긴장 까지 고조되면서 뉴욕증시 가 급락했다. 유가는 올랐다."
    assert first_sentence(spaced) == "중동 긴장까지 고조되면서 뉴욕증시가 급락했다."
    body = "첫 문단이다. 둘째 문장이다.\n\n둘째 문단은 빼야 한다."
    assert summarize(body) == "첫 문단이다. 둘째 문장이다."


def test_morning_view_keeps_the_full_story_and_a_chart_note(tmp_path):
    noted = tmp_path / "data" / "notes" / "morning5"
    noted.mkdir(parents=True)
    (noted / "2026-12-10.json").write_text(
        '{"items":[{"n":1,"figures":["점도표는 3월 3.25%에서 12월 4.65%로 올라갔다."]}]}',
        encoding="utf-8",
    )
    view = morning_view(
        {
            "date": "2026-12-10",
            "hook": "매파연준",
            "lead": "연준이 금리를 올렸다. 시장은 되돌렸다.",
            "markets": [],
            "items": [
                {
                    "n": 1,
                    "headline": "연준, 25bp 인상",
                    "body": "연준은 기준금리를 올렸다.\n\n위원들은 추가 인상을 시사했다.",
                    "figures": [{"after": 0}],
                }
            ],
        },
        root=tmp_path,
    )
    assert view["items"][0]["paragraphs"] == [
        "연준은 기준금리를 올렸다.",
        {"figure": "점도표는 3월 3.25%에서 12월 4.65%로 올라갔다."},
        "위원들은 추가 인상을 시사했다.",
    ]
    earlier = morning_view(
        {
            "date": "2026-12-09",
            "hook": "어제",
            "lead": "어제 문장이다.",
            "markets": [],
            "items": [
                {
                    "n": 1,
                    "headline": "어제 소식",
                    "body": "첫 문단만 보인다.\n\n둘째 문단은 빼 둔다.",
                    "figures": [{"after": 0}],
                }
            ],
        },
        root=tmp_path,
    )
    assert earlier["items"][0]["summary"] == "첫 문단만 보인다."
    assert "paragraphs" not in earlier["items"][0]


def test_new_layout_starts_on_oct_23_and_keeps_older_days():
    sections = [
        {"heading": "Five things you need to know", "body": "One.\n\nTwo."},
        {"heading": "On the move", "body": "movers"},
        {"heading": "Election scenarios", "body": "essay"},
        {"heading": "Word from Wall Street", "body": "quote"},
    ]
    older = daily_view({"date": "2026-10-22", "headline": "Old", "sections": sections})
    current = daily_view({"date": "2026-10-23", "headline": "New", "sections": sections})
    assert "five" not in older
    assert older["sections"] == ["Election scenarios"]
    assert current["five"] == ["One.", "Two."]
    assert current["commentary"][0]["heading"] == "Election scenarios"
    assert current["commentary"][0]["summary"] == "essay"
    quoted = daily_view(
        {
            "date": "2026-12-10",
            "headline": "Warsh warning",
            "sections": sections,
            "quotes": [{"name": "Bitcoin", "value": "$47,802.08", "change": "-4.4%"}],
        }
    )
    assert quoted["quotes"] == [{"name": "Bitcoin", "value": "$47,802.08", "change": "-4.4%"}]


def test_quote_notes_use_the_close_ahead_of_the_letter(tmp_path):
    letter = [{"name": "Bitcoin", "value": "$47,802.08", "change": "-4.4%"}, {"name": "Nikkei", "value": "59,814.04", "change": "+0.8%"}]
    noted = tmp_path / "data" / "notes" / "quotes"
    noted.mkdir(parents=True)
    (noted / "2026-12-10.json").write_text(
        '{"quotes":['
        '{"name":"KOSPI","value":"5,351.09","change":"+1.7%"},'
        '{"name":"Bitcoin","value":"$46,876.63","change":"-7.0%"},'
        '{"name":"Gold","value":"$3,745.80","change":"-1.5%"}'
        "]}",
        encoding="utf-8",
    )
    (noted / "2026-12-11.json").write_text(
        '{"quotes":[{"name":"KOSPI","value":"5,064.32","change":"-5.4%"}]}',
        encoding="utf-8",
    )
    filled = load_quote_notes(tmp_path, "2026-12-10")
    assert merge_quotes(letter, filled) == [
        {"name": "KOSPI", "value": "5,351.09", "change": "+1.7%"},
        {"name": "Nikkei", "value": "59,814.04", "change": "+0.8%"},
        {"name": "Bitcoin", "value": "$46,876.63", "change": "-7.0%"},
        {"name": "Gold", "value": "$3,745.80", "change": "-1.5%"},
    ]
    days = {
        "2026-12-10": {"daily": {"quotes": letter}},
        "2026-12-11": {"daily": None},
    }
    _apply_quote_notes(days, tmp_path)
    assert [row["name"] for row in days["2026-12-10"]["daily"]["quotes"]] == ["KOSPI", "Nikkei", "Bitcoin", "Gold"]
    assert days["2026-12-10"]["daily"]["quotes"][2]["value"] == "$46,876.63"
    assert days["2026-12-11"]["quotes"] == [{"name": "KOSPI", "value": "5,064.32", "change": "-5.4%"}]


def test_latest_daily_keeps_the_full_commentary_and_a_chart_note(tmp_path):
    noted = tmp_path / "data" / "notes" / "markets_daily"
    noted.mkdir(parents=True)
    (noted / "2026-12-10.json").write_text(
        '{"sections":[{"heading":"Fed put","figures":["The S&P 500 fell to about 7,150 while Warsh spoke."]}]}',
        encoding="utf-8",
    )
    sections = [
        {"heading": "Five things you need to know", "body": "One.\n\nTwo."},
        {
            "heading": "Fed put",
            "body": "First paragraph.\n\nSecond paragraph stays.",
            "figures": [{"after": 0}],
        },
    ]
    view = daily_view({"date": "2026-12-10", "headline": "Warsh warning", "sections": sections}, root=tmp_path)
    assert view["five"] == ["One.", "Two."]
    assert view["commentary"][0]["paragraphs"] == [
        "First paragraph.",
        {"figure": "The S&P 500 fell to about 7,150 while Warsh spoke."},
        "Second paragraph stays.",
    ]


def test_day_list_keeps_only_the_latest_month():
    dates = ["2026-10-24", "2026-09-24", "2026-09-23", "2026-08-01"]
    assert recent_dates(dates, date(2026, 10, 24)) == ["2026-10-24", "2026-09-24"]


def test_reviews_follow_the_days_still_in_the_window():
    week = narrative_for("Tech", [{"date": "2026-10-19"}, {"date": "2026-10-20"}, {"date": "2026-10-23"}])
    assert "코어위브" in week and "블랙스톤" in week and "내렸다" in week and "그런데" in week
    assert "엔비디아" not in week and not week.startswith("전환.")
    shifted = narrative_for("Tech", [{"date": "2026-10-23"}])
    assert "블랙스톤" in shifted and "내렸다" in shifted
    assert "코어위브" not in shifted and not shifted.startswith("약세.")
    month = narrative_for("Tech", [{"date": "2026-10-07"}, {"date": "2026-10-15"}, {"date": "2026-10-23"}])
    assert "엔비디아" in month and "부실" in month and "블랙스톤" in month
    assert narrative_for("Macro", []) == "변화없음."
    macro = narrative_for("Macro", [
        {"date": "2026-10-19"},
        {"date": "2026-10-20"},
        {"date": "2026-10-21"},
        {"date": "2026-10-22"},
        {"date": "2026-10-23"},
    ])
    assert "12%" in macro and "1.99조" in macro and "146bp" in macro
    assert "150bp" in macro and "159.4bp" in macro and "178bp" in macro
    assert "그리고" in macro and "그래서" in macro
    shifted = narrative_for("Macro", [{"date": "2026-10-23"}])
    assert "178bp" in shifted and "146bp" not in shifted


def test_each_mail_day_opens_its_own_week():
    days = {
        "2026-10-22": {"morning": {"hook": "佛10년물 5%", "items": [], "markets": []}, "daily": None},
        "2026-10-23": {"morning": {"hook": "나스닥 급락", "items": [{"headline": "佛국채 불안"}], "markets": []}, "daily": None},
    }
    weeks = week_windows(days, ["2026-10-23", "2026-10-22"])
    monday = date(2026, 10, 23) - timedelta(days=date(2026, 10, 23).weekday())
    assert weeks["2026-10-23"]["start"] == monday.isoformat()
    assert weeks["2026-10-22"]["start"] == monday.isoformat()
    assert weeks["2026-10-23"]["end"] == "2026-10-23"
    assert len(weeks["2026-10-23"]["span"]) == 5


def test_themes_stay_on_three_lanes():
    days = {
        "2026-10-14": {
            "morning": {"hook": "AI 균열", "items": [{"headline": "반도체주 급락"}], "markets": []},
            "daily": {"headline": "Tech week", "sections": ["CoreWeave bonds slide"]},
        },
        "2026-10-15": {
            "morning": {"hook": "물가", "items": [{"headline": "반도체 6일째"}], "markets": []},
            "daily": {"headline": "Calm", "sections": ["CoreWeave’s yikes moment"]},
        },
        "2026-10-16": {
            "morning": None,
            "daily": {"headline": "A single oil note", "sections": ["브렌트유가 올랐다"]},
        },
    }
    themes = themes_for(days, date(2026, 10, 12), date(2026, 10, 18))
    assert [theme["name"] for theme in themes] == ["Macro", "Geopolitics", "Tech"]
    tech = themes[2]
    assert tech["days"] == 2
    assert any(hit["cited"] for hit in tech["hits"])


def test_weekend_review_keeps_topics_mentioned_twice():
    assert review_friday(date(2026, 11, 13)) == date(2026, 11, 6)
    assert review_friday(date(2026, 11, 14)) == date(2026, 11, 13)
    assert review_friday(date(2026, 11, 15)) == date(2026, 11, 13)
    assert review_friday(date(2026, 11, 16)) == date(2026, 11, 13)

    def morning(headlines, markets=None):
        return {
            "morning": {
                "items": [{"headline": headline} for headline in headlines],
                "markets": markets or [],
            },
            "daily": {"five": []},
        }

    days = {
        "2026-11-09": morning(["앤트로픽 IPO 눈높이", "미·이란 합의"]),
        "2026-11-10": morning(
            ["엔비디아 추격", "연준 추가 인상", "이란 유가 급락"],
            [
                {"name": "나스닥 100 지수", "value": "1", "change": "-1.0%"},
                {"name": "美 국채 10년물 금리", "value": "5.00%", "change": "+0.01"},
                {"name": "브렌트 원유 선물", "value": "$90", "change": "-2.0%"},
            ],
        ),
        "2026-11-11": morning(["앤트로픽 IPO 승부수", "미국채 10년물 다시 5%", "브렌트유 90달러 아래"]),
        "2026-11-12": morning(["엔비디아 강세론 균열"]),
        "2026-11-13": morning(["젠슨 황 시대 끝난 엔비디아", "연준 인플레 경고", "유가 상승"]),
        "2026-11-16": morning(["단발 뉴스"]),
    }
    weeks = week_windows(days, ["2026-11-13", "2026-11-16"])
    last = weeks["2026-11-13"]
    assert last["start"] == "2026-11-09"
    assert last["span"] == ["2026-11-09", "2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13"]
    assert [issue["name"] for issue in last["issues"]] == ["이란", "금리", "엔비디아", "앤트로픽"]
    iran = last["issues"][0]
    assert iran["metric"]["points"]["2026-11-10"]["value"] == "$90"
    assert iran["cells"]["2026-11-09"] == "미·이란 합의"
    assert weeks["2026-11-16"]["issues"] == []
    assert issues_for(days, date(2026, 11, 16), date(2026, 11, 20)) == []


def test_week_quotes_compare_friday_closes_and_keep_the_note(tmp_path):
    days = {
        "2026-12-04": {
            "morning": {"markets": [{"name": "S&P 500", "value": "100", "change": "+0.1%"}, {"name": "US 10Y", "value": "5.09%", "change": "+0.03"}]},
            "daily": None,
        },
        "2026-12-11": {
            "morning": {"markets": [{"name": "S&P 500", "value": "90", "change": "-1%"}, {"name": "US 10Y", "value": "4.91%", "change": "-0.04"}]},
            "daily": {"quotes": [{"name": "Bitcoin", "value": "$110", "change": "+1%"}]},
        },
    }
    quotes = week_quotes(days, date(2026, 12, 7), date(2026, 12, 11), {"Bitcoin": "100"})
    assert quotes[0] == {"name": "S&P 500", "value": "90", "change": "-10.0%"}
    assert quotes[1] == {"name": "US 10Y", "value": "4.91%", "change": "-0.18"}
    assert quotes[2] == {"name": "Bitcoin", "value": "$110", "change": "+10.0%"}
    noted = tmp_path / "data" / "notes" / "weeks"
    noted.mkdir(parents=True)
    (noted / "2026-12-11.json").write_text(
        '{"lead":"나스닥 급락","base":{"Bitcoin":"100"},"moves":[{"name":"나스닥","quote":"S&P 500","line":"조사가 밀었다.","hits":[{"date":"2026-12-11","series":"오전","headline":"엔비디아"}]}]}',
        encoding="utf-8",
    )
    week = week_windows(days, ["2026-12-11"], root=tmp_path)["2026-12-11"]
    assert week["lead"] == "나스닥 급락"
    assert week["moves"][0]["change"] == "-10.0%"
    assert week["moves"][0]["hits"][0]["headline"] == "엔비디아"
    updated = week_quotes(
        days,
        date(2026, 12, 7),
        date(2026, 12, 11),
        {"Bitcoin": "100"},
        {"Nasdaq 100": "80", "S&P 500": "70"},
    )
    assert updated[0] == {"name": "S&P 500", "value": "70", "change": "-30.0%"}


def test_close_notes_replace_the_morning_letter(tmp_path):
    noted = tmp_path / "data" / "notes" / "quotes"
    noted.mkdir(parents=True)
    (noted / "2026-12-18.json").write_text(
        '{"quotes":[{"name":"S&P 500","value":"7,301.33","change":"+1.5%"},'
        '{"name":"KOSPI","value":"5,150.48","change":"-0.1%"}]}',
        encoding="utf-8",
    )
    days = {
        "2026-12-18": {
            "morning": {"markets": [{"name": "S&P 500", "value": "7,196.60", "change": "+3.2%"}]},
            "daily": {"quotes": []},
        }
    }
    _apply_quote_notes(days, tmp_path)
    assert days["2026-12-18"]["morning"]["markets"][0]["value"] == "7,301.33"
    assert days["2026-12-18"]["daily"]["quotes"] == [{"name": "KOSPI", "value": "5,150.48", "change": "-0.1%"}]


def test_weekly_closes_wait_until_saturday_morning():
    friday = date(2026, 12, 11)
    kst = ZoneInfo("Asia/Seoul")
    assert not closes_ready(friday, datetime(2026, 12, 12, 8, 59, tzinfo=kst))
    assert closes_ready(friday, datetime(2026, 12, 12, 9, 0, tzinfo=kst))
