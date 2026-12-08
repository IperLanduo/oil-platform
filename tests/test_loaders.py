"""測試「讀檔」：正常檔案要讀得對，壞掉的檔案要給看得懂的錯誤，而不是讓程式當掉。"""
import pandas as pd
import pytest

import loaders
from conftest import SAMPLE_EEG, apple_xml, apple_zip, as_upload


# ---------- ASUS CSV ----------
def test_asus_csv_normal(sample_csv_bytes):
    df = loaders.load_watch_file(as_upload(sample_csv_bytes, "watch.csv"))
    assert len(df) == 306
    assert pd.api.types.is_datetime64_any_dtype(df["time"])
    clean, removed = loaders.clean_watch(df)
    assert len(clean) == 276 and len(removed) == 30          # 30 筆 RMSSD=0 的失敗量測被移除


def test_asus_csv_empty_file():
    with pytest.raises(ValueError, match="空的"):
        loaders.load_watch_file(as_upload(b"", "empty.csv"))


def test_asus_csv_header_only(sample_csv_bytes):
    header = sample_csv_bytes.split(b"\n")[0] + b"\n"
    with pytest.raises(ValueError, match="沒有任何量測資料"):
        loaders.load_watch_file(as_upload(header, "header.csv"))


def test_asus_csv_missing_columns():
    with pytest.raises(ValueError, match="少了這些欄位"):
        loaders.load_watch_file(as_upload("時間 (Time),心跳 (HR)\n2026-11-20 10:00,70\n".encode(), "x.csv"))


def test_asus_csv_bad_dates_dropped(sample_csv_bytes):
    lines = sample_csv_bytes.decode("utf-8-sig").split("\n")
    first = lines[1].split(",")
    first[0] = "不是日期"
    lines[1] = ",".join(first)
    df = loaders.load_watch_file(as_upload("\n".join(lines).encode(), "x.csv"))
    assert len(df) == 305                                     # 只丟掉日期壞掉的那一列


def test_abnormal_values_removed(sample_csv_bytes):
    df = loaders.load_watch_csv(as_upload(sample_csv_bytes, "x.csv"))
    df.loc[0, "sys"] = 300                                    # 生理上不可能的收縮壓
    clean, removed = loaders.clean_watch(df)
    assert "收縮壓超出" in " ".join(removed["reason"])


# ---------- Apple 健康 ----------
def test_apple_xml_with_bp():
    df = loaders.load_watch_file(as_upload(apple_xml(), "export.xml"))
    bp = df[df["type"] == 1]
    assert len(bp) == 1 and bp.iloc[0]["sys"] == 121 and bp.iloc[0]["dia"] == 79
    assert (df["device"] == "ASUS VivoWatch 6").any()        # 從 device 欄位抓出真正的手錶名字
    assert pd.api.types.is_datetime64_any_dtype(df["time"])


def test_apple_xml_without_bp_time_is_datetime():
    # 曾經出過的錯：沒有血壓時，時間欄變成文字，算每天平均就當掉
    df = loaders.load_watch_file(as_upload(apple_xml(with_bp=False), "export.xml"))
    assert pd.api.types.is_datetime64_any_dtype(df["time"])
    assert (df["type"] == 129).all()


def test_apple_zip_chinese_name():
    df = loaders.load_watch_file(as_upload(apple_zip(), "輸出.zip"))
    assert len(df) > 0


def test_broken_zip():
    with pytest.raises(ValueError, match="ZIP"):
        loaders.load_watch_file(as_upload(b"this is not a zip", "export.zip"))


def test_broken_xml():
    with pytest.raises(ValueError, match="格式壞掉"):
        loaders.load_watch_file(as_upload(apple_xml()[:300], "export.xml"))


def test_other_xml_rejected():
    with pytest.raises(ValueError, match="不是 Apple"):
        loaders.load_watch_file(as_upload(b"<gpx><trk/></gpx>", "route.xml"))


# ---------- 腦波 ----------
def test_eeg_excel():
    eeg = loaders.load_eeg_excel(SAMPLE_EEG)
    assert eeg["date"].nunique() == 8 and "Meditation" in eeg


# ---------- 用記錄的時間分擦前／擦後 ----------
def test_sessions_from_experiments():
    t = pd.date_range("2026-11-20 10:00", periods=8, freq="10min")
    clean = pd.DataFrame({"time": t, "sys": range(8), "type": 1})
    exps = pd.DataFrame({"oil_time": [pd.Timestamp("2026-11-20 10:25")], "before_min": [30], "after_min": [30]})
    s = loaders.sessions_from_experiments(clean, exps)
    assert (s["階段"] == "擦前").sum() == 3                   # 10:00、10:10、10:20
    assert (s["階段"] == "擦後").sum() == 3                   # 10:30、10:40、10:50（10:25 後 30 分鐘內）


def test_sessions_from_experiments_empty():
    assert loaders.sessions_from_experiments(pd.DataFrame({"time": []}), pd.DataFrame()).empty


# ---------- 腦波儀原始 CSV（一秒一列） ----------
def _fake_raw_eeg(seconds=1800, bad_from=1500):
    """做一份假的原始腦波：從 00:00:00 開始每秒一列，第 bad_from 秒之後電極掉了（訊號 0）。"""
    lines = ["Time,Good Signal(0~100),Attention,Meditation,Pressure,Delta,Theta,Low Alpha,High Alpha,"
             "Low Beta,High Beta,Low Gamma,High Gamma"]
    start = pd.Timestamp("2026-11-26 00:00:00")
    for i in range(seconds):
        t = (start + pd.Timedelta(seconds=i)).strftime("%Y/%m/%d_%H:%M:%S")
        if i >= bad_from:
            lines.append(f"{t},0,0,0,100,1,1,1,1,1,1,1,1")
        else:
            med = 40 if i < 600 else 60            # 前 10 分鐘放鬆度 40，之後 60
            lines.append(f"{t},100,50,{med},{100 - med},10,10,10,10,10,10,10,10")
    return as_upload("\n".join(lines).encode(), "1126_1.csv")


def test_eeg_raw_drops_bad_signal():
    raw = loaders.load_eeg_raw_csv(_fake_raw_eeg())
    good, report = loaders.clean_eeg_raw(raw)
    assert report["總列數"] == 1800 and report["可用列數"] == 1500
    assert (good["signal"] == 100).all()


def test_eeg_raw_to_stages():
    good, _ = loaders.clean_eeg_raw(loaders.load_eeg_raw_csv(_fake_raw_eeg()))
    eeg = loaders.eeg_raw_to_stages(good, "2026-11-26 00:10")
    by = eeg.set_index(eeg["stage"].astype(str))["Meditation"]
    # 擦前 = 00:05～00:10；擦油後 0～5 分鐘（00:10～00:15）照實驗流程不算
    assert by["pre"] == 40 and by["5 min"] == 60
    assert "0 min" not in by
    # 00:25 之後訊號都壞了，所以 15 min（00:25～00:30）以後不該出現
    assert "15 min" not in by and "25 min" not in by
    assert list(eeg.columns[:2]) == ["date", "stage"]


def test_protocol_oil_time():
    raw = loaders.load_eeg_raw_csv(_fake_raw_eeg())
    assert loaders.protocol_oil_time(raw) == pd.Timestamp("2026-11-26 00:05:00")


def test_eeg_raw_rejects_other_csv():
    with pytest.raises(ValueError, match="不像腦波儀"):
        loaders.load_eeg_raw_csv(as_upload(b"a,b\n1,2\n", "x.csv"))
