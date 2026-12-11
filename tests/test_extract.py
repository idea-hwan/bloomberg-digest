from __future__ import annotations

from app.extract import choose_text, parse_raw

MORNING_PLAIN = """
안녕하세요.

1. 미국 물가가 다시 가속했다
9월 CPI가 예상을 웃돌았다. 연준 인하 기대가 밀렸다.

2. 반도체는 6거래일째 올랐다
삼성전자와 SK하이닉스가 동반 강세였다.

3. 유가
중동 공급 우려가 이어졌다.

4. 환율
원달러는 1380원대.

5. 오늘 일정
미시간대 소비심리가 나온다.

수신 거부 | 구독 해지
""".strip()

MORNING_HTML = """
<html><body>
<ol>
<li>미국 물가<br>CPI가 올랐다</li>
<li>반도체<br>6일째</li>
<li>유가<br>공급 우려</li>
<li>환율<br>1380원</li>
<li>일정<br>소비심리</li>
</ol>
수신 거부
</body></html>
"""

MARKETS_PLAIN = """
Markets Daily

Tech's rough week

Good morning. Tech led the selloff as yields climbed.

Traders now look to earnings for a reason to buy the dip.

What to watch
Taiwan Semiconductor reports Thursday.

Elsewhere
Oil rose on supply concerns.

You received this email because you subscribed.
""".strip()


def _raw(**overrides) -> dict:
    base = {
        "gmail_id": "abc123",
        "series": "morning5",
        "date": "2026-10-15",
        "subject": "【오늘 아침 꼭 알아야 할 5가지】美인플레 가속, 반도체 6일째",
        "from": "Bloomberg <news@bloomberg.net>",
        "plain": MORNING_PLAIN,
        "html": "",
        "text": "",
    }
    base.update(overrides)
    return base


def test_morning5_extracts_hook_and_five_items():
    text = choose_text(MORNING_PLAIN, "")
    parsed = parse_raw(_raw(text=text))
    assert parsed["hook"] == "美인플레 가속, 반도체 6일째"
    assert parsed["body_parsed"] is True
    assert [item["n"] for item in parsed["items"]] == [1, 2, 3, 4, 5]
    assert parsed["items"][1]["headline"] == "반도체는 6거래일째 올랐다"
    assert "수신 거부" not in parsed["text"]
    assert "수신 거부" not in parsed["items"][-1]["summary"]


def test_morning5_falls_back_to_html_list():
    parsed = parse_raw(_raw(text="짧은 본문", html=MORNING_HTML))
    assert parsed["body_parsed"] is True
    assert parsed["items"][0]["headline"] == "미국 물가"
    assert len(parsed["items"]) == 5


def test_markets_daily_subject_and_sections():
    text = choose_text(MARKETS_PLAIN, "")
    parsed = parse_raw(
        _raw(
            series="markets_daily",
            subject="Markets Daily: Tech's rough week - Plus, why Taiwan's pro stock pickers are quiet",
            text=text,
            plain=MARKETS_PLAIN,
        )
    )
    assert parsed["headline"] == "Tech's rough week"
    assert parsed["secondary"] == "why Taiwan's pro stock pickers are quiet"
    assert parsed["lead"].startswith("Good morning.")
    assert [section["heading"] for section in parsed["sections"]] == ["What to watch", "Elsewhere"]
    assert "You received this" not in parsed["text"]
    assert parsed["body_parsed"] is True


def test_markets_daily_keeps_five_snapshot_quotes():
    parsed = parse_raw(
        _raw(
            series="markets_daily",
            subject="Markets Daily: Warsh warning",
            html="""
            <html><body>
            <p>Market Snapshot S&amp;P 500 futures 7,219.50 -0.6% Stoxx Europe 600 Index 651.68 -0.7%
            Korea's Kospi Index 5,223.94 -0.3% Nikkei 225 59,814.04 +0.8%
            China CSI 300 Index 4,101.34 +2.3% Bitcoin $47,802.08 -4.4% Spot gold $3,648.84 -2.3%
            US 10-year Treasury yield 4.95% -0.00 Market data as of 05:54 AM ET.</p>
            <h3>Five things you need to know</h3>
            <p>Stocks fell.</p>
            </body></html>
            """,
        )
    )
    assert parsed["quotes"] == [
        {"name": "KOSPI", "value": "5,223.94", "change": "-0.3%"},
        {"name": "Nikkei", "value": "59,814.04", "change": "+0.8%"},
        {"name": "CSI 300", "value": "4,101.34", "change": "+2.3%"},
        {"name": "Bitcoin", "value": "$47,802.08", "change": "-4.4%"},
        {"name": "Gold", "value": "$3,648.84", "change": "-2.3%"},
    ]


MORNING_MAIL = """
<html><body>
<p>블룸버그 뉴스 한글팀은 평일 오전 7시 30분, 하루를 시작하기 전에 꼭 알아야 할 글로벌 뉴스 5가지를 엄선해 전해드립니다. 한글 뉴스레터는 무료로 제공되며, 여기 로 들어가서 이메일 주소를 입력해 구독하실 수 있습니다. 뉴욕증시는 크게 하락했다.</p>
<table>
<tr><td>S&P 500 지수</td><td>7,718.94</td><td>-1.1%</td></tr>
<tr><td>구독 취소 Bloomberg.com 문의처</td><td>서울</td><td>주소</td></tr>
</table>
<h3>美 9월 CPI</h3>
<p>물가가 0.6% 올랐다.</p>
<p>근원 CPI도 0.3% 올랐다.</p>
<h3>반도체</h3>
<p>6일째 하락했다.</p>
<h3>유가</h3>
<p>브렌트가 올랐다.</p>
<p>최다열람기사 (직전 8시간 기준)</p>
<p>다른 기사 제목</p>
<p>팔로우하세요</p>
</body></html>
"""

MARKETS_MAIL = """
<html><body>
<h3>Five things you need to know</h3>
<p>Stocks fell as the AI trade cracked.</p>
<p>Follow the news that matters to you</p>
<p>Introducing Your News, a curated news feed.</p>
<h3>Calm shattered</h3>
<p>The streak of tranquility is over.</p>
<p>Tech stocks faced heavy losses.</p>
<h3>Test Your Knowledge</h3>
<p>Today's clue is:</p>
<h3>What else we’re reading</h3>
<p>Arrested OpenAI Engineer Had One-Way Ticket</p>
<p>Please share your thoughts on how we’re doing and what we’re missing.</p>
<h3>Enjoying Markets Daily? You might also like:</h3>
<p>Odd Lots for Joe Weisenthal</p>
</body></html>
"""


def test_morning_html_keeps_stories_and_drops_ads():
    parsed = parse_raw(
        _raw(
            html=MORNING_MAIL,
            text="광고가 섞인 원문",
        )
    )
    assert [item["headline"] for item in parsed["items"]] == ["美 9월 CPI", "반도체", "유가"]
    assert "근원 CPI도 0.3% 올랐다." in parsed["items"][0]["body"]
    assert "최다열람" not in parsed["items"][-1]["body"]
    assert parsed["lead"] == "뉴욕증시는 크게 하락했다."
    assert parsed["markets"] == [{"name": "S&P 500 지수", "value": "7,718.94", "change": "-1.1%"}]
    assert "팔로우" not in parsed["text"]
    assert "구독하실 수 있습니다" not in parsed["text"]
    assert parsed["body_parsed"] is True


def test_morning_html_marks_a_chart_before_the_story():
    parsed = parse_raw(
        _raw(
            html="""
            <html><body>
            <img src="https://assets.bwbx.io/logo.png">
            <p>전문가들은 이번 결정이 매파적이었다고 평가했다.</p>
            <img src="https://assets.bwbx.io/fed.png">
            <h3>연준, 25bp 인상</h3>
            <p>연준은 기준금리를 25bp 인상했다.</p>
            </body></html>
            """,
        )
    )
    assert parsed["items"][0]["figures"] == [{"after": -1}]
    assert "bwbx" not in parsed["text"]


def test_morning_html_marks_a_chart_slot_inside_the_story():
    parsed = parse_raw(
        _raw(
            html="""
            <html><body>
            <h3>연준, 25bp 인상</h3>
            <p>연준은 기준금리를 25bp 인상했다.</p>
            <img src="https://assets.bwbx.io/chart.png">
            <p>위원들은 내년 추가 인상을 시사했다.</p>
            <h3>캐나다, 금리 인상</h3>
            <p>캐나다중앙은행도 금리를 올렸다.</p>
            </body></html>
            """,
        )
    )
    assert parsed["items"][0]["body"] == "연준은 기준금리를 25bp 인상했다.\n\n위원들은 내년 추가 인상을 시사했다."
    assert parsed["items"][0]["figures"] == [{"after": 0}]
    assert "figures" not in parsed["items"][1]
    assert "bwbx" not in parsed["text"]


def test_markets_html_keeps_sections_and_drops_promos():
    parsed = parse_raw(
        _raw(
            series="markets_daily",
            subject="Markets Daily: Calm no more - Plus, CoreWeave",
            html=MARKETS_MAIL,
            text="광고가 섞인 원문",
        )
    )
    assert [section["heading"] for section in parsed["sections"]] == [
        "Five things you need to know",
        "Calm shattered",
        "What else we’re reading",
    ]
    assert parsed["sections"][0]["body"] == "Stocks fell as the AI trade cracked."
    assert "Tech stocks faced heavy losses." in parsed["sections"][1]["body"]
    assert "Please share your thoughts" not in parsed["text"]
    assert "Odd Lots" not in parsed["text"]
    assert "Follow the news" not in parsed["text"]
    assert parsed["secondary"] == "CoreWeave"


def test_unknown_series_uses_generic_parser():
    parsed = parse_raw(_raw(series="odd_lots", subject="Odd Lots: something", text="본문입니다. " * 30))
    assert parsed["parser"] == "generic"
    assert parsed["body_parsed"] is True
    assert parsed["raw_path"] == "data/raw/odd_lots/2026-10-15/abc123.json"


def test_money_stuff_keeps_sections_and_title():
    parsed = parse_raw(
        _raw(
            series="money_stuff",
            subject="Money Stuff: You Don’t Have to Vote Your Stock",
            html="""
            <html><body>
            <h3>Proxy non-voting</h3>
            <p>Shareholders skip the votes that do not matter.</p>
            <p>Managers still want a record.</p>
            <h3>Things happen</h3>
            <p>A roundup of other notes.</p>
            <p>Follow us on the social networks.</p>
            </body></html>
            """,
        )
    )
    assert parsed["parser"] == "money_stuff"
    assert parsed["title"] == "You Don’t Have to Vote Your Stock"
    assert [section["heading"] for section in parsed["sections"]] == ["Proxy non-voting", "Things happen"]
    assert parsed["sections"][0]["body"] == "Shareholders skip the votes that do not matter.\n\nManagers still want a record."
    assert parsed["sections"][1]["body"] == "A roundup of other notes."
    assert parsed["body_parsed"] is True


def test_money_stuff_keeps_quoted_paragraphs():
    parsed = parse_raw(
        _raw(
            series="money_stuff",
            subject="Money Stuff: You Can Text About Work Now",
            html="""
            <html><body>
            <h3>Inter-office memoranda</h3>
            <p>Levine sets up the quote.</p>
            <blockquote>
              <p>Finance, ultimately, depends on trust.</p>
              <p>Keep the written record.</p>
            </blockquote>
            <p>He goes on.</p>
            </body></html>
            """,
        )
    )
    assert parsed["sections"][0]["body"] == (
        "Levine sets up the quote.\n\n"
        "Finance, ultimately, depends on trust.\n\n"
        "Keep the written record.\n\n"
        "He goes on."
    )


def test_things_happen_puts_each_item_on_its_own_line():
    parsed = parse_raw(
        _raw(
            series="money_stuff",
            subject="Money Stuff: What If the Stocks Are Fake?",
            html="""
            <html><body>
            <h3>Things happen</h3>
            <p>M.L.B. Pitcher Found Guilty in Sports Betting Case . “AI is a macro factor now.” Asset managers revamp their websites.</p>
            <p>[1] A footnote stays together. It has two sentences.</p>
            </body></html>
            """,
        )
    )
    assert parsed["sections"][0]["body"] == (
        "M.L.B. Pitcher Found Guilty in Sports Betting Case.\n"
        "“AI is a macro factor now.”\n"
        "Asset managers revamp their websites.\n\n"
        "[1] A footnote stays together. It has two sentences."
    )


def test_crypto_keeps_the_column_and_drops_the_tv_promo():
    parsed = parse_raw(
        _raw(
            series="crypto",
            subject="Immutable dilemma",
            html="""
            <html><body>
            <h3>Immutable dilemma</h3>
            <p>Tornado Cash mixes funds.</p>
            <img src="https://assets.bwbx.io/tornado.png">
            <blockquote><em>Code is law.</em></blockquote>
            <h3>Charting it out</h3>
            <p>Bitcoin is back under 90,000.</p>
            <img src="https://assets.bwbx.io/btc.png">
            <h3>What we’re reading (and writing)</h3>
            <p>A note on quantum risk.</p>
            <h3>What we’re watching on Bloomberg TV</h3>
            <p>Tonight at 6.</p>
            <h3>More from Bloomberg</h3>
            <p>Subscribe to more letters.</p>
            </body></html>
            """,
        )
    )
    assert parsed["parser"] == "crypto"
    assert parsed["title"] == "Immutable dilemma"
    assert [section["heading"] for section in parsed["sections"]] == [
        "Immutable dilemma",
        "Charting it out",
        "What we’re reading (and writing)",
    ]
    assert parsed["sections"][0]["body"] == "Tornado Cash mixes funds.\n\nCode is law."
    assert parsed["sections"][0]["figures"] == [{"after": 0}]
    assert parsed["sections"][1]["figures"] == [{"after": 0}]
    assert "Tonight" not in parsed["text"]
    assert "Subscribe" not in parsed["text"]
    assert "bwbx" not in parsed["text"]


def test_authers_keeps_text_and_drops_charts():
    parsed = parse_raw(
        _raw(
            series="authers",
            subject="American exceptionalism is showing some cracks",
            html="""
            <html><body>
            <img src="https://assets.bwbx.io/chart.png">
            <h3>Today’s Points:</h3>
            <ul><li>Nvidia has dropped 24%.</li><li>The merger is off.</li></ul>
            <h3>King Dollar</h3>
            <p>The dollar has surged more than 9%.</p>
            <img src="https://assets.bwbx.io/dollar.png" alt="dollar chart">
            <p>Follow us on the social networks.</p>
            </body></html>
            """,
        )
    )
    assert parsed["parser"] == "authers"
    assert parsed["title"] == "American exceptionalism is showing some cracks"
    assert [section["heading"] for section in parsed["sections"]] == ["Today’s Points:", "King Dollar"]
    assert parsed["sections"][0]["body"] == "Nvidia has dropped 24%.\n\nThe merger is off."
    assert parsed["sections"][1]["body"] == "The dollar has surged more than 9%."
    assert parsed["sections"][1]["figures"] == [{"after": 0}]
    assert "bwbx" not in parsed["text"]


def test_authers_keeps_quotes_beside_the_chart_slot():
    parsed = parse_raw(
        _raw(
            series="authers",
            subject="The Fed hawks take flight in unison",
            html="""
            <html><body>
            <h3>A Win for the Hawks</h3>
            <p>The committee voted together.</p>
            <img src="https://assets.bwbx.io/chart.png">
            <blockquote><em>This is a quote from the room (74%).</em></blockquote>
            <p>More From Bloomberg Opinion</p>
            </body></html>
            """,
        )
    )
    section = parsed["sections"][0]
    assert section["body"] == "The committee voted together.\n\nThis is a quote from the room (74%)."
    assert section["figures"] == [{"after": 0}]
    assert "bwbx" not in parsed["text"]
    assert "More From" not in section["body"]
