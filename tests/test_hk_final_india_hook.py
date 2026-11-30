"""The actual India calendar retains explicit sessions and unknown-date failure."""

import json

import pandas as pd
import pytest

from src.hk_final.three_market import reviewed_india_calendar


def test_shared_india_hook_obeys_holidays_special_hours_and_unknown_dates(tmp_path):
    path = tmp_path / "sessions.json"
    path.write_text(
        json.dumps(
            {
                "timezone": "Asia/Kolkata",
                "source": "synthetic interface fixture; not exchange evidence",
                "sessions": {"2024-01-01": [], "2024-01-02": [["18:00", "19:00"]]},
            }
        )
    )
    calendar = reviewed_india_calendar(path)
    assert not calendar.is_open(pd.Timestamp("2024-01-01T09:00Z"))
    assert not calendar.is_open(pd.Timestamp("2024-01-02T04:00Z"))
    assert calendar.is_open(pd.Timestamp("2024-01-02T12:30Z"))
    with pytest.raises(ValueError, match="coverage"):
        calendar.is_open(pd.Timestamp("2024-01-03T12:30Z"))
