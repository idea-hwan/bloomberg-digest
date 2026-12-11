from datetime import datetime
from zoneinfo import ZoneInfo

from automation.scheduler_ingest import due, publishes

KST = ZoneInfo("Asia/Seoul")


def test_ingest_runs_five_times_a_day():
    last = None
    for hour in (9, 12, 15, 18, 21):
        moment = datetime(2026, 10, 19, hour, 0, tzinfo=KST)
        assert due(moment, last)
        assert not due(moment, (moment.date(), hour))
        last = (moment.date(), hour)
    assert not due(datetime(2026, 10, 19, 9, 1, tzinfo=KST), None)
    assert not due(datetime(2026, 10, 19, 8, 0, tzinfo=KST), None)
    assert not due(datetime(2026, 10, 19, 20, 0, tzinfo=KST), None)


def test_page_publishes_at_each_run():
    for hour in (9, 12, 15, 18, 21):
        assert publishes(datetime(2026, 10, 19, hour, 0, tzinfo=KST))
    assert not publishes(datetime(2026, 10, 19, 8, 0, tzinfo=KST))
    assert not publishes(datetime(2026, 10, 19, 20, 0, tzinfo=KST))
