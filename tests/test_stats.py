"""測試統計與健康判讀。"""
import pandas as pd

import experiment_view as ev
import health_rules as hr


def test_paired_compare_ci_and_effect():
    before = pd.Series([120, 125, 130, 128, 122])
    after = pd.Series([115, 121, 126, 125, 118])
    r = ev.paired_compare(before, after)
    assert r["組數 n"] == 5
    assert r["95% CI 下限"] < r["平均變化(後-前)"] < r["95% CI 上限"]
    assert r["效果量 dz"] < 0 and ev.effect_words(r["效果量 dz"]) == "大"


def test_paired_compare_too_few():
    r = ev.paired_compare(pd.Series([120, 121]), pd.Series([118, 119]))
    assert r["t 檢定 p 值"] is None
    assert "太少" in ev.explain_p(r["t 檢定 p 值"])


def test_explain_p_no_causal_claim():
    text = ev.explain_p(0.01, n=5)
    assert "不能證明是精油造成" in text and "不穩定" in text


def test_hr_graded_only_from_manual():
    t = pd.date_range("2026-11-20", periods=10, freq="h")
    auto = pd.DataFrame({"time": t, "type": 129, "sys": None, "dia": None, "hr": 95.0, "rmssd": None})
    s = hr.summarize_user(auto.astype({"sys": float, "dia": float, "rmssd": float}), pd.DataFrame())
    assert s["hr"]["grade"] == hr.REF                           # 只有全天心跳 → 不分級
    manual = auto.assign(type=1, hr=70.0)
    s2 = hr.summarize_user(manual.astype({"sys": float, "dia": float, "rmssd": float}), pd.DataFrame())
    assert s2["hr"]["grade"] == hr.GOOD


def test_bad_count_reported():
    t = pd.date_range("2026-11-20", periods=4, freq="h")
    df = pd.DataFrame({"time": t, "type": 1, "sys": [110.0, 112, 140, 111], "dia": [70.0, 72, 90, 71],
                       "hr": 70.0, "rmssd": 45.0})
    s = hr.summarize_user(df, pd.DataFrame())
    assert s["bp"]["n"] == 4 and s["bp"]["n_bad"] == 1         # 平均正常，但有 1 筆偏高要被看見
