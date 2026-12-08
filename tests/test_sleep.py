"""睡眠紀錄：存進資料庫、同一天不會覆蓋、有用 vs 沒用精油的比較。"""
import pandas as pd

import database as db
import sleep_view


def night(date, used_oil, score, deep=90):
    return {"date": pd.Timestamp(date), "used_oil": used_oil, "oil": "薰衣草" if used_oil else "",
            "score": score, "in_bed_min": 388, "asleep_min": 327, "awake_min": 61, "rem_min": 83,
            "light_min": 151, "deep_min": deep, "spo2": 97, "hr": 58, "turns": 6, "notes": ""}


def test_add_sleep_never_overwrites():
    db.register_user("sleeper", "睡", "QA", "abcd1234", "abcd1234")
    assert db.add_sleep("sleeper", **night("2026-12-08", 1, 90)) is True
    assert db.add_sleep("sleeper", **night("2026-12-08", 1, 85)) is False   # 同一天再存：不覆蓋
    df = db.get_sleep("sleeper")
    assert len(df) == 1 and df["score"].iloc[0] == 90
    db.delete_sleep("sleeper", "2026-12-08")
    assert db.get_sleep("sleeper").empty


def test_compare_groups():
    df = pd.DataFrame([night("2026-12-01", 1, 90, 100), night("2026-12-02", 0, 70, 60),
                       night("2026-12-03", 1, 88, 95), night("2026-12-04", 0, 72, 65)])
    t = sleep_view.compare_groups(df).set_index("指標")
    assert t.loc["睡眠分數", "用精油 平均"] == 89 and t.loc["睡眠分數", "沒用精油 平均"] == 71
    assert t.loc["睡眠分數", "p 值"] < 0.05
    assert round(t.loc["深眠比例", "用精油 平均"], 1) == round((100 + 95) / 2 / 388 * 100, 1)


def test_hm():
    assert sleep_view.hm(327) == "5h 27m" and sleep_view.hm(None) == "—"


def test_parse_screenshot_items():
    """不跑真正的辨識，直接給「辨識出來的字和位置」，檢查配對邏輯（同一列、取最右邊的幾h幾m）。"""
    import sleep_ocr
    items = [(450, 350, "2026/12/08 週二"),
             (740, 40, "睡眠分數"), (745, 800, "90"), (750, 900, "/100"),
             (865, 40, "睡眠時間"), (865, 740, "5 h"), (866, 830, "27"),
             (1100, 40, "總時"), (1095, 730, "6 h28 m"),
             (1230, 80, "清醒"), (1225, 480, "15"), (1222, 730, "1h1m"),
             (1360, 80, "REM"), (1350, 730, "1h23m"),
             (1485, 80, "眠"), (1470, 730, "2 h31m"),
             (1610, 80, "深眠"), (1600, 730, "1 h33m"),
             (1740, 80, "平均血氧参考值"), (1730, 870, "97"),
             (1870, 80, "平均心率"), (1860, 870, "58"),
             (1995, 40, "翻身次数"), (1985, 900, "6")]
    items = [(y, x, sleep_ocr._fix(t)) for y, x, t in items]
    got = sleep_ocr.parse_items(items)
    assert got == {"date": "2026-12-08", "score": 90, "asleep_min": 327, "in_bed_min": 388, "awake_min": 61,
                   "rem_min": 83, "light_min": 151, "deep_min": 93, "spo2": 97, "hr": 58, "turns": 6}


def test_parse_duration_variants():
    """App 的時間寫法，加上 OCR 常見的讀錯（h 被讀成 n）。"""
    import sleep_ocr
    cases = {"1h33m": 93, "5 h 27": 327, "4 n57 m": 297, "45 m": 45, "1 h6ml": 66, "2 h": 120, "": None}
    for text, minutes in cases.items():
        assert sleep_ocr.parse_duration(text) == minutes, text


def test_parse_english_labels():
    import sleep_ocr
    items = [(402, 335, "2026/12/01 Tue"), (713, 33, "Sleep score"), (710, 783, "79"),
             (842, 37, "Sleep total time"), (839, 723, "4 n57"), (1109, 37, "Total Time"), (1110, 723, "5 n42"),
             (560, 33, "Awake"),                                    # 圖表旁邊的圖例：右邊沒有數字，要跳過
             (1241, 76, "Awake"), (1241, 467, "13%"), (1240, 818, "45"), (1252, 933, "m"),
             (2024, 32, "Flips"), (2021, 854, "13")]
    got = sleep_ocr.parse_items(items)
    assert got == {"date": "2026-12-01", "score": 79, "asleep_min": 297, "in_bed_min": 342,
                   "awake_min": 45, "turns": 13}


def test_table_to_records():
    table = pd.DataFrame([{"日期": "2026-12-01", "有用精油？": "沒有", "精油種類": "", "檢查": "", "睡眠分數": 79,
                           "平均血氧": 96, "平均心率": 77, "翻身次數": 13, "睡眠時間": "4h 57m", "總時": "5h 42m",
                           "清醒": "0h 45m", "REM": "0h 13m", "淺眠": "3h 38m", "深眠": "1h 06m", "備註": ""}])
    rec = sleep_view.table_to_records(table)[0]
    assert rec["used_oil"] == 0 and rec["asleep_min"] == 297 and rec["deep_min"] == 66 and rec["score"] == 79


def test_compare_groups_object_columns():
    """訪客模式：欄位裡有 None，pandas 變成 object 型態，也不能當掉。"""
    import pandas as pd
    import sleep_view
    rows = [{"date": f"2026-12-0{i}", "used_oil": i % 2, "score": 70 + i, "in_bed_min": 480,
             "asleep_min": 420, "awake_min": 30, "rem_min": 90, "light_min": 250,
             "deep_min": 80 + i, "spo2": None, "hr": 60, "turns": None} for i in range(1, 7)]
    df = pd.DataFrame(rows).astype(object)
    out = sleep_view.compare_groups(df)
    assert out.loc[out["指標"].str.contains("分數|分"), "p 值"].notna().any()


def test_as_numbers_for_charts():
    """object 型態的分數要轉成真正的數字，不然 plotly 會把它當成一串文字、長條畫不出來。"""
    import pandas as pd
    import sleep_view
    df = pd.DataFrame([{"date": "2026-12-03", "used_oil": 1, "score": 71, "spo2": None}]).astype(object)
    out = sleep_view.as_numbers(df)
    assert out["score"].dtype.kind in "if" and out["used_oil"].dtype.kind in "if"
    assert str(out["date"].dtype).startswith("datetime64")
