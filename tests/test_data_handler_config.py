"""
tests/test_data_handler_config.py
=================================
Sprint 3.5b — khoá contract của config injection (trả nợ kỹ thuật).

Hai điều PHẢI đúng mãi mãi:
  1. DataHandler()              -> đọc settings.yaml (hành vi CŨ, không đổi)
  2. DataHandler(config=dict)   -> dùng dict, KHÔNG đọc file
"""
import sys
from pathlib import Path
import pytest
import yaml
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.data.data_handler import DataHandler

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "configs" / "settings.yaml"


def _paths():
    return yaml.safe_load(CFG.read_text(encoding="utf-8"))["paths"]


def test_no_arg_reads_settings_file():
    """TƯƠNG THÍCH NGƯỢC: gọi không tham số vẫn đọc settings.yaml như cũ."""
    expected = yaml.safe_load(CFG.read_text(encoding="utf-8"))["data"]
    h = DataHandler()
    assert h.ticker == expected["ticker"]
    assert h.start_date == expected["start_date"]
    assert h.end_date == expected["end_date"]


def test_injected_config_overrides_file():
    cfg = {"data": {"ticker": "SPY", "start_date": "2007-01-01",
                    "end_date": "2024-12-31"},
           "paths": _paths()}
    h = DataHandler(config=cfg)
    assert h.ticker == "SPY"
    assert h.start_date == "2007-01-01"


def test_injection_does_not_touch_settings_file():
    """Điểm cốt lõi: inject KHÔNG được ghi vào settings.yaml."""
    before = CFG.read_text(encoding="utf-8")
    DataHandler(config={"data": {"ticker": "XXX", "start_date": "2020-01-01",
                                 "end_date": "2020-12-31"},
                        "paths": _paths()})
    assert CFG.read_text(encoding="utf-8") == before


def test_multiple_tickers_same_session():
    """Chính lý do trả nợ: nhiều ticker trong CÙNG một phiên."""
    p = _paths()
    tickers = ["SPY", "ORCL", "JPM"]
    handlers = [
        DataHandler(config={"data": {"ticker": t, "start_date": "2020-01-01",
                                     "end_date": "2024-12-31"}, "paths": p})
        for t in tickers
    ]
    assert [h.ticker for h in handlers] == tickers


def test_missing_key_raises_clearly():
    with pytest.raises(KeyError):
        DataHandler(config={"paths": _paths()})     # thiếu 'data'
