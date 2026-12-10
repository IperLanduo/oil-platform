"""測試資料庫：匯入、重複資料、來源標記、出錯時不留半套資料、登入鎖定。"""
import pandas as pd
import pytest

import database as db
from conftest import apple_zip, as_upload


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    db.init_db()
    ok, _ = db.register_user("tester", "測試員", "QA", "abcd1234", "abcd1234")
    assert ok


def test_import_csv_source_and_duplicates(sample_csv_bytes):
    msg = db.import_watch_file("tester", as_upload(sample_csv_bytes, "watch.csv"))
    assert "新增 306 筆" in msg
    again = db.import_watch_file("tester", as_upload(sample_csv_bytes, "watch.csv"))
    assert "新增 0 筆" in again                              # 同一個檔案再傳一次，不會重複
    w = db.get_watch("tester")
    assert set(w["source"]) == {db.SRC_ASUS_CSV}
    assert w["imported_at"].notna().all()


def test_import_apple_zip_source():
    db.import_watch_file("tester", as_upload(apple_zip(), "輸出.zip"))
    assert db.SRC_APPLE_ZIP in set(db.get_watch("tester")["source"])


def test_failed_import_leaves_nothing():
    before = len(db.get_watch("tester"))
    with pytest.raises(ValueError):
        db.import_watch_file("tester", as_upload(b"broken", "x.zip"))
    assert len(db.get_watch("tester")) == before


def test_no_simulate_sync():
    """平台不能再有「模擬同步」：使用者帳號裡只能有自己上傳的資料。"""
    assert not hasattr(db, "simulate_sync")

def test_login_lockout():
    for _ in range(db.MAX_FAILS):
        ok, _ = db.login("tester", "wrong-password")
        assert not ok
    ok, msg = db.login("tester", "abcd1234")                  # 就算密碼對，鎖住期間也不能登入
    assert not ok and "鎖住" in msg


def test_production_blocks_demo_password(monkeypatch):
    monkeypatch.setattr(db, "PRODUCTION", True)
    ok, msg = db.login("emp01", db.DEMO_PASSWORD)
    assert not ok and "正式模式" in msg


def test_change_password():
    db.register_user("pwuser", "改密碼", "QA", "abcd1234", "abcd1234")
    assert db.change_password("pwuser", "abcd1234", "newpass99", "newpass99")[0]
    assert db.login("pwuser", "newpass99")[0]


def test_experiments_roundtrip():
    db.add_experiment("tester", "2026-11-20 10:25", "薰衣草", "2 滴", "塗抹", "剛喝咖啡", 30, 60)
    e = db.get_experiments("tester")
    assert len(e) == 1 and e.iloc[0]["oil"] == "薰衣草"
    db.delete_experiment("tester", e.iloc[0]["id"])
    assert db.get_experiments("tester").empty


def test_import_eeg_df_saves_stages():
    import loaders
    t = pd.date_range("2026-11-26 00:00", periods=1200, freq="s")
    good = pd.DataFrame({"time": t, "signal": 100, "Attention": 50, "Meditation": 55})
    eeg = loaders.eeg_raw_to_stages(good, "2026-11-26 00:10")
    db.register_user("eegtester", "測試", "研發", "password123", "password123")
    assert "已保存 1 天" in db.import_eeg_df("eegtester", eeg)
    saved = db.get_eeg("eegtester")
    assert set(saved["stage"].astype(str)) == {"pre", "5 min"}


def test_import_eeg_never_overwrites():
    """同一天再上傳一次（數字不一樣），原本存的數據不能被蓋掉；刪掉之後才能重存。"""
    import loaders
    t = pd.date_range("2026-11-28 00:00", periods=1200, freq="s")
    first = loaders.eeg_raw_to_stages(pd.DataFrame({"time": t, "signal": 100, "Attention": 50, "Meditation": 55}),
                                      "2026-11-28 00:10")
    second = loaders.eeg_raw_to_stages(pd.DataFrame({"time": t, "signal": 100, "Attention": 10, "Meditation": 10}),
                                       "2026-11-28 00:10")
    db.register_user("eegkeep", "測試", "研發", "password123", "password123")
    db.import_eeg_df("eegkeep", first)
    msg = db.import_eeg_df("eegkeep", second)
    assert "沒有重存" in msg and "2026-11-28" in msg
    saved = db.get_eeg("eegkeep")
    assert (saved.loc[saved["stage"].astype(str) == "pre", "Meditation"] == 55).all()
    db.delete_eeg_day("eegkeep", "2026-11-28")
    assert db.eeg_days("eegkeep") == []
    assert "已保存 1 天" in db.import_eeg_df("eegkeep", second)


def test_demo_users_are_flagged_and_welcome_is_honest():
    """示範帳號要能被認出來；歡迎通知不能再說「會自動同步」。"""
    assert db.is_demo_user("emp01") and not db.is_demo_user("eegkeep")
    notes = db.get_notifications("emp01")
    assert not notes["body"].str.contains("自動同步到這裡").any()
    assert notes["body"].str.contains("模擬").any()


def test_production_seeds_no_fake_people(tmp_path, monkeypatch):
    """正式模式第一次啟動：不產生虛構員工；有設定管理員密碼才建立 admin。"""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "prod.db")
    monkeypatch.setattr(db, "PRODUCTION", True)
    monkeypatch.setenv("SCENTIQ_ADMIN_PASSWORD", "realpass123")
    db.init_db()
    users = db.get_users()
    assert list(users["username"]) == ["admin"]
    assert db.get_watch("emp01").empty
    ok, _ = db.login("admin", "realpass123")
    assert ok
