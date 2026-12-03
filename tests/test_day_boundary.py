"""练习日界：每天凌晨 5 点切日，05:00 前仍算前一天。"""
from datetime import date, datetime

import app.config as cfg


class _FakeDateTime(datetime):
    fake_now = None

    @classmethod
    def now(cls, tz=None):
        return cls.fake_now


def test_practice_today_rolls_over_at_5am(monkeypatch):
    monkeypatch.setattr(cfg, "datetime", _FakeDateTime)
    # 04:59 仍属前一天
    _FakeDateTime.fake_now = datetime(2026, 12, 2, 4, 59)
    assert cfg.practice_today() == date(2026, 12, 1)
    # 05:00 起算新的一天
    _FakeDateTime.fake_now = datetime(2026, 12, 2, 5, 0)
    assert cfg.practice_today() == date(2026, 12, 2)
    # 深夜 23:59 正常属当天
    _FakeDateTime.fake_now = datetime(2026, 12, 2, 23, 59)
    assert cfg.practice_today() == date(2026, 12, 2)


def test_today_endpoint_uses_practice_day(client):
    from tests.conftest import register
    _, hdr = register(client, "dayb@example.com")
    d = client.get("/api/today", headers=hdr).json()["date"]
    assert d == cfg.practice_today().isoformat()
