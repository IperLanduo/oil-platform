"""
database.py：示範用的「資料庫」。

真正的產品會有帳號系統、雲端資料庫、手錶自動上傳。
比賽展示階段不需要那麼複雜，所以我們用 Python 內建的 SQLite：
它就是「一個檔案（scentiq_demo.db）裡面裝了好幾張表格」，不用另外安裝任何東西。

這個檔案負責：
1. 建立表格（帳號、手錶資料、腦波資料、修改請求、通知）。
2. 第一次啟動時，用範例資料「變出」幾位虛擬員工（不是真人資料）。
3. 模擬「裝置同步」：按一下按鈕，就幫某位員工多產生一天的資料。
4. 修改請求：管理員提出 → 員工同意/拒絕 → 同意才真的改，並通知員工。
5. 自動警示：某人的數據「不太樂觀」時，自動通知管理員。

想重來（回到剛開始的示範狀態）？把 scentiq_demo.db 刪掉，重新啟動平台就好。
"""

import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

import health_rules as hr_rules
import loaders

HERE = Path(__file__).parent
# 資料庫檔案位置。可以用環境變數 SCENTIQ_DB 換成別的檔案（自動測試會用一個暫時的資料庫，才不會弄亂你的資料）。
DB_PATH = Path(os.environ.get("SCENTIQ_DB", HERE / "scentiq_demo.db"))

# 正式模式：設定環境變數 SCENTIQ_PRODUCTION=1 才會打開。
# 打開後：不顯示展示帳號、不能用展示密碼登入、開發者捷徑強制關閉。
def _setting(name: str) -> str:
    """讀一個設定值：先看環境變數，再看 Streamlit 雲端的「Secrets」。都沒有就回傳空字串。"""
    if os.environ.get(name):
        return os.environ[name]
    try:
        import streamlit as st
        return str(st.secrets.get(name, ""))
    except Exception:          # 沒有 secrets 設定檔（例如在自己電腦上）就當作沒設定
        return ""


def _production_flag() -> bool:
    """環境變數，或 Streamlit 雲端「Secrets」設定裡寫 SCENTIQ_PRODUCTION = "1"，都算打開。"""
    return _setting("SCENTIQ_PRODUCTION") == "1"


PRODUCTION = _production_flag()

# 資料來源的名字集中寫在這裡，畫面上才能一致地判斷「這筆是不是模擬資料」
SRC_SIM_SEED = "模擬資料（示範帳號）"
SRC_SIM_SYNC = "模擬資料（示範同步）"
SRC_ASUS_CSV = "ASUS CSV 匯入"
SRC_APPLE_XML = "Apple 健康 XML 匯入"
SRC_APPLE_ZIP = "Apple 健康 ZIP 匯入"


def is_demo_user(username) -> bool:
    """是不是虛構的示範帳號（emp01～emp08）？他們的手錶、腦波數據全部都是程式模擬的。"""
    return username in {e[0] for e in EMPLOYEES}


def is_simulated(source) -> bool:
    """這筆資料是不是模擬出來的？（舊版資料庫裡的「示範資料」「裝置同步（示範）」也算）"""
    return isinstance(source, str) and ("模擬" in source or "示範" in source)
SAMPLE_WATCH = HERE / "sample_data" / "watch_blood_pressure.csv"
SAMPLE_EEG = HERE / "sample_data" / "eeg_summary.xlsx"

WATCH_FIELDS = ["sys", "dia", "hr", "stress", "rmssd"]
FIELD_NAMES = {"sys": "收縮壓", "dia": "舒張壓", "hr": "心跳", "stress": "壓力指數", "rmssd": "RMSSD"}

# ---------------------------------------------------------------------------
# 虛擬帳號。名字都是虛構的。
# offsets 是「跟範例資料差多少」：例如 sys=+32 代表這個人的收縮壓比範例資料高 32。
# 我們故意讓幾個人某些數據不太好，這樣才能示範「自動通知管理員」。
# ---------------------------------------------------------------------------
ADMIN = ("admin", "張專員", "健康管理室")
EMPLOYEES = [
    ("emp01", "王小明", "業務部", dict(sys=0, dia=0, hr=0, rmssd=1.0, med=0, att=0)),
    ("emp02", "林雅婷", "研發部", dict(sys=-6, dia=-3, hr=-3, rmssd=1.25, med=5, att=3)),
    ("emp03", "陳建宏", "業務部", dict(sys=32, dia=25, hr=8, rmssd=0.8, med=-5, att=0)),     # 血壓偏高
    ("emp04", "黃美玲", "人資部", dict(sys=20, dia=8, hr=4, rmssd=0.95, med=-3, att=-2)),    # 血壓一般
    ("emp05", "張家豪", "研發部", dict(sys=6, dia=4, hr=26, rmssd=0.45, med=-14, att=-6)),   # HRV 偏低
    ("emp06", "李佩珊", "財務部", dict(sys=-2, dia=0, hr=2, rmssd=1.1, med=-26, att=-10)),   # 腦波放鬆度偏低
    ("emp07", "吳俊傑", "研發部", dict(sys=8, dia=5, hr=6, rmssd=0.9, med=-2, att=4)),
    ("emp08", "蔡宜君", "財務部", dict(sys=-8, dia=-4, hr=-2, rmssd=1.3, med=6, att=2)),
]


def connect():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ---------------------------------------------------------------------------
# 1. 建表格
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    username TEXT PRIMARY KEY, name TEXT, dept TEXT, role TEXT, offsets TEXT, salt TEXT, pw_hash TEXT);
CREATE TABLE IF NOT EXISTS watch(
    id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, time TEXT, device TEXT, type INTEGER,
    sys REAL, dia REAL, hr REAL, stress REAL, rmssd REAL, source TEXT,
    UNIQUE(username, time));
CREATE TABLE IF NOT EXISTS eeg(
    username TEXT, date TEXT, stage TEXT, metric TEXT, value REAL,
    PRIMARY KEY(username, date, stage, metric));
CREATE TABLE IF NOT EXISTS change_requests(
    id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, requested_by TEXT, created_at TEXT,
    record_id INTEGER, record_time TEXT, field TEXT, old_value REAL, new_value REAL, reason TEXT,
    status TEXT, decided_at TEXT);
CREATE TABLE IF NOT EXISTS experiments(
    id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, oil_time TEXT, oil TEXT, amount TEXT,
    method TEXT, notes TEXT, before_min INTEGER, after_min INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS sleep(
    username TEXT, date TEXT, used_oil INTEGER, oil TEXT, score REAL, in_bed_min REAL, asleep_min REAL,
    awake_min REAL, rem_min REAL, light_min REAL, deep_min REAL, spo2 REAL, hr REAL, turns REAL,
    notes TEXT, created_at TEXT, PRIMARY KEY(username, date));
CREATE TABLE IF NOT EXISTS login_attempts(
    username TEXT PRIMARY KEY, fails INTEGER DEFAULT 0, locked_until TEXT);
CREATE TABLE IF NOT EXISTS notifications(
    id INTEGER PRIMARY KEY AUTOINCREMENT, to_user TEXT, created_at TEXT, category TEXT,
    title TEXT, body TEXT, about_user TEXT, is_read INTEGER DEFAULT 0, handled INTEGER DEFAULT 0,
    dedup_key TEXT UNIQUE);
"""


def init_db():
    """建好表格；如果還沒有任何帳號，就產生示範資料。"""
    conn = connect()
    conn.executescript(SCHEMA)
    # 舊版資料庫沒有密碼欄位：自動補上，並把示範帳號的密碼設成 DEMO_PASSWORD
    cols = [r[1] for r in conn.execute("PRAGMA table_info(users)")]
    if "pw_hash" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN salt TEXT")
        conn.execute("ALTER TABLE users ADD COLUMN pw_hash TEXT")
    # 舊版資料庫沒有「匯入時間」欄位：自動補上
    if "imported_at" not in [r[1] for r in conn.execute("PRAGMA table_info(watch)")]:
        conn.execute("ALTER TABLE watch ADD COLUMN imported_at TEXT")
    for (u,) in conn.execute("SELECT username FROM users WHERE pw_hash IS NULL").fetchall():
        salt, h = hash_password(DEMO_PASSWORD)
        conn.execute("UPDATE users SET salt=?, pw_hash=? WHERE username=?", (salt, h, u))
    # 舊版的歡迎通知寫「資料會自動同步」，但平台其實沒有自動同步 → 改成正確的說法
    conn.execute("UPDATE notifications SET body=? WHERE body=?", (WELCOME_BODY, OLD_WELCOME_BODY))
    conn.commit()
    has_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    # 清掉「未來」的資料：舊版的「立即同步」每按一次就往後加一天，按多了會跑到還沒到的日期。
    # 真實的手錶不可能傳來明天的資料，所以每次啟動都把時間晚於「現在」的紀錄刪掉。
    now = pd.Timestamp.now()
    conn.execute("DELETE FROM watch WHERE time > ?", (now.strftime("%Y-%m-%d %H:%M:%S"),))
    conn.execute("DELETE FROM eeg WHERE date > ?", (now.strftime("%Y-%m-%d"),))
    conn.commit()
    conn.close()
    if not has_users:
        if PRODUCTION:
            seed_production_admin()   # 正式模式：不產生虛構員工，只建立真正的管理員
        else:
            seed_demo()


def seed_production_admin():
    """
    正式模式（例如雲端網站）第一次啟動：不放任何虛構員工和模擬數據。
    只有在 Secrets 裡設定 SCENTIQ_ADMIN_PASSWORD（至少 8 字）時，才建立管理員帳號 admin。
    沒設定就沒有管理員，大家只能自己註冊一般用戶。
    """
    pw = _setting("SCENTIQ_ADMIN_PASSWORD")
    if len(pw) < 8:
        return
    conn = connect()
    conn.execute("INSERT OR IGNORE INTO users(username,name,dept,role,offsets,salt,pw_hash) VALUES (?,?,?,?,?,?,?)",
                 (ADMIN[0], "管理員", ADMIN[2], "admin", "{}", *hash_password(pw)))
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# 2. 產生虛擬員工的資料
# ---------------------------------------------------------------------------
def _transform_watch(base: pd.DataFrame, off: dict, rng) -> pd.DataFrame:
    """把範例手錶資料「改造」成某位員工的資料：加上個人差異 + 一點隨機雜訊。"""
    d = base.copy()
    n = len(d)
    failed = d["stress"].isna() | (d["rmssd"] <= 0)          # 量測失敗的列保留原樣，讓清理功能也能示範
    d["sys"] = (d["sys"] + off["sys"] + rng.normal(0, 3, n)).round()
    d["dia"] = (d["dia"] + off["dia"] + rng.normal(0, 2, n)).round()
    d["hr"] = (d["hr"] + off["hr"] + rng.normal(0, 2, n)).round()
    new_rmssd = (d["rmssd"] * off["rmssd"] * rng.normal(1, 0.08, n)).round().clip(lower=5)
    d.loc[~failed, "rmssd"] = new_rmssd[~failed]
    new_stress = (d["stress"] + (off["rmssd"] - 1) * 25 + rng.normal(0, 3, n)).round().clip(0, 100)
    d.loc[~failed, "stress"] = new_stress[~failed]
    return d


def _transform_eeg(base: pd.DataFrame, off: dict, rng) -> pd.DataFrame:
    d = base.copy()
    n = len(d)
    d["Attention"] = (d["Attention"] + off["att"] + rng.normal(0, 3, n)).clip(1, 100)
    d["Meditation"] = (d["Meditation"] + off["med"] + rng.normal(0, 3, n)).clip(1, 100)
    if "Pressure" in d:
        d["Pressure"] = 100 - d["Meditation"]
    for c in d.columns:
        if c not in ("date", "stage", "Attention", "Meditation", "Pressure"):
            d[c] = d[c] * rng.lognormal(0, 0.1, n)
    return d


def _insert_watch(conn, username, df, source):
    """把手錶資料寫進資料庫。source = 資料來源（例如「ASUS CSV 匯入」），並記下匯入時間。"""
    imported = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = [(username, t.strftime("%Y-%m-%d %H:%M:%S"), r.device, int(r.type),
             *[None if pd.isna(getattr(r, f)) else float(getattr(r, f)) for f in WATCH_FIELDS], source, imported)
            for t, r in zip(df["time"], df.itertuples())]
    cur = conn.executemany(
        "INSERT OR IGNORE INTO watch(username,time,device,type,sys,dia,hr,stress,rmssd,source,imported_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    return cur.rowcount


def _insert_eeg(conn, username, df):
    """
    存腦波資料。規則：已經存過的日期「不覆蓋」，整天跳過，回傳被跳過的日期清單。
    （要重存某一天，請先刪掉那天，避免不小心把真實數據蓋掉。）
    """
    have = {d for (d,) in conn.execute("SELECT DISTINCT date FROM eeg WHERE username=?", (username,))}
    df = df.copy()
    df["_d"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    skipped = sorted(set(df["_d"]) & have)
    df = df[~df["_d"].isin(have)].drop(columns="_d")
    metrics = [c for c in df.columns if c not in ("date", "stage")]
    long = df.melt(id_vars=["date", "stage"], value_vars=metrics, var_name="metric").dropna()
    conn.executemany("INSERT INTO eeg VALUES (?,?,?,?,?)",
                     [(username, pd.Timestamp(r.date).strftime("%Y-%m-%d"), str(r.stage), r.metric, float(r.value))
                      for r in long.itertuples()])
    return skipped


def eeg_days(username) -> list:
    conn = connect()
    days = [d for (d,) in conn.execute("SELECT DISTINCT date FROM eeg WHERE username=? ORDER BY date", (username,))]
    conn.close()
    return days


def delete_eeg_day(username, date):
    """刪掉某一天的腦波資料（只有使用者自己按「刪除」才會刪）。"""
    conn = connect()
    conn.execute("DELETE FROM eeg WHERE username=? AND date=?", (username, pd.Timestamp(date).strftime("%Y-%m-%d")))
    conn.commit()
    conn.close()


def _skip_note(skipped):
    return ("" if not skipped else
            f" 這幾天之前已經存過，為了不覆蓋原本的數據，沒有重存：{'、'.join(skipped)}。")


OLD_WELCOME_BODY = "你的 ASUS VivoWatch 與 BrainLink 腦波儀資料會自動同步到這裡。"
WELCOME_BODY = ("這是虛構的示範帳號，裡面的手錶與腦波數據都是程式模擬的。"
                "平台目前不會自動同步裝置，真實資料要到「🔄 裝置同步」自己上傳。")


def seed_demo():
    """第一次啟動：建立帳號，並把範例資料改造成 8 位虛擬員工的資料。"""
    base_watch = loaders.load_watch_csv(SAMPLE_WATCH)
    base_eeg = loaders.load_eeg_excel(SAMPLE_EEG)
    yesterday = pd.Timestamp.now().normalize() - pd.Timedelta(days=1)
    # 把日期整體往後移，讓資料剛好結束在「昨天」，看起來像最近才同步的
    watch_shift = yesterday - base_watch["time"].max().normalize()
    eeg_shift = yesterday - base_eeg["date"].max()

    conn = connect()
    conn.execute("INSERT INTO users(username,name,dept,role,offsets,salt,pw_hash) VALUES (?,?,?,?,?,?,?)",
                 (*ADMIN, "admin", "{}", *hash_password(DEMO_PASSWORD)))
    for i, (user, name, dept, off) in enumerate(EMPLOYEES):
        rng = np.random.default_rng(100 + i)          # 固定亂數種子：每次重建都一模一樣，方便展示
        conn.execute("INSERT INTO users(username,name,dept,role,offsets,salt,pw_hash) VALUES (?,?,?,?,?,?,?)",
                     (user, name, dept, "user", json.dumps(off), *hash_password(DEMO_PASSWORD)))
        w = _transform_watch(base_watch, off, rng)
        w["time"] = w["time"] + watch_shift + pd.Timedelta(minutes=int(rng.integers(0, 15)))
        w["device"] = f"VIVOWATCH-DEMO-{i + 1:02d}"
        _insert_watch(conn, user, w, SRC_SIM_SEED)
        e = _transform_eeg(base_eeg, off, rng)
        e["date"] = e["date"] + eeg_shift
        _insert_eeg(conn, user, e)
        notify(conn, user, "系統", "歡迎使用 香當有感 ScentiQ", WELCOME_BODY)
    conn.commit()
    conn.close()
    for user, *_ in EMPLOYEES:
        check_alerts(user)


# ---------------------------------------------------------------------------
# 帳號：註冊與登入
# ---------------------------------------------------------------------------
DEMO_PASSWORD = "demo1234"   # 示範帳號共用的密碼（只用在展示）


def hash_password(password, salt_hex=None):
    """
    密碼絕對不能「原樣」存進資料庫，否則資料庫外流時，所有人的密碼都會被看光。
    我們存的是「雜湊值」：把密碼加上一段隨機的鹽（salt），用 PBKDF2 演算法攪拌 20 萬次，
    得到一串看不出原本密碼的亂碼。登入時把輸入的密碼用同樣方法再算一次，結果一樣就代表密碼正確。
    """
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return salt.hex(), h.hex()


MAX_FAILS = 5          # 連續錯幾次就鎖住
LOCK_MINUTES = 15      # 鎖多久


def verify_login(username, password):
    """帳號密碼正確就回傳 True。（只檢查密碼，不處理鎖定；登入請用 login()）"""
    conn = connect()
    row = conn.execute("SELECT salt, pw_hash FROM users WHERE username=?", (username,)).fetchone()
    conn.close()
    if row is None or row["pw_hash"] is None:
        return False
    return hash_password(password, row["salt"])[1] == row["pw_hash"]


def login(username, password):
    """
    登入。回傳 (成功與否, 訊息)。
    為了防止壞人一直猜密碼：同一個帳號連續錯 5 次，就鎖住 15 分鐘。
    """
    now = datetime.now()
    conn = connect()
    row = conn.execute("SELECT fails, locked_until FROM login_attempts WHERE username=?", (username,)).fetchone()
    if row and row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > now:
        conn.close()
        left = int((datetime.fromisoformat(row["locked_until"]) - now).total_seconds() // 60) + 1
        return False, f"這個帳號因為密碼錯太多次，暫時鎖住了，請約 {left} 分鐘後再試。"
    if verify_login(username, password):
        if PRODUCTION and password == DEMO_PASSWORD:
            conn.close()
            return False, "正式模式不能使用展示用的預設密碼，請聯絡管理員重設密碼。"
        conn.execute("DELETE FROM login_attempts WHERE username=?", (username,))
        conn.commit()
        conn.close()
        return True, ""
    fails = (row["fails"] if row else 0) + 1
    locked = (now + pd.Timedelta(minutes=LOCK_MINUTES)).isoformat(timespec="seconds") if fails >= MAX_FAILS else None
    conn.execute("INSERT OR REPLACE INTO login_attempts(username, fails, locked_until) VALUES (?,?,?)",
                 (username, 0 if locked else fails, locked))
    conn.commit()
    conn.close()
    if locked:
        return False, f"密碼錯誤太多次，帳號已鎖住 {LOCK_MINUTES} 分鐘。"
    # 不說是「帳號錯」還是「密碼錯」，免得壞人用來猜哪些帳號存在
    return False, f"帳號或密碼錯誤。（再錯 {MAX_FAILS - fails} 次會暫時鎖住）"


def change_password(username, old, new, new2):
    """改密碼。回傳 (成功與否, 訊息)。"""
    if not verify_login(username, old):
        return False, "目前的密碼不對。"
    if len(new) < 8:
        return False, "新密碼至少要 8 個字。"
    if new != new2:
        return False, "兩次輸入的新密碼不一樣。"
    if new == DEMO_PASSWORD:
        return False, "不能使用展示用的預設密碼。"
    salt, h = hash_password(new)
    conn = connect()
    conn.execute("UPDATE users SET salt=?, pw_hash=? WHERE username=?", (salt, h, username))
    conn.commit()
    conn.close()
    return True, "密碼已更新。"


def register_user(username, name, dept, password, password2):
    """
    員工自己註冊。回傳 (成功與否, 訊息)。
    為了安全，自己註冊只能成為「一般用戶」，不能自己註冊成管理員；
    管理員帳號應該由公司指定，否則任何人都能註冊成管理員偷看全公司的健康資料。
    """
    username = username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_]{3,20}", username):
        return False, "帳號只能用英文字母、數字、底線，長度 3–20 個字。"
    if not name.strip():
        return False, "請填寫姓名。"
    if len(password) < 8:
        return False, "密碼至少要 8 個字。"
    if password != password2:
        return False, "兩次輸入的密碼不一樣。"
    if get_user(username):
        return False, "這個帳號已經有人用了，請換一個。"
    salt, h = hash_password(password)
    off = dict(sys=0, dia=0, hr=0, rmssd=1.0, med=0, att=0)   # 新帳號：同步時產生「平均」的示範資料
    conn = connect()
    conn.execute("INSERT INTO users(username,name,dept,role,offsets,salt,pw_hash) VALUES (?,?,?,?,?,?,?)",
                 (username, name.strip(), dept.strip() or "未填部門", "user", json.dumps(off), salt, h))
    notify(conn, username, "系統", "註冊成功，歡迎使用 香當有感 ScentiQ",
           "你目前還沒有資料。到「🔄 裝置同步」分頁上傳手錶檔案，就會開始累積你的數據。"
           "（也可以按「模擬同步」產生示範資料，但那不是真實量測。）")
    conn.commit()
    conn.close()
    return True, "註冊成功！請用新帳號登入。"


# ---------------------------------------------------------------------------
# 讀資料
# ---------------------------------------------------------------------------
def get_users(role=None) -> pd.DataFrame:
    conn = connect()
    q = "SELECT username, name, dept, role FROM users" + (" WHERE role=?" if role else "")
    df = pd.read_sql_query(q, conn, params=(role,) if role else ())
    conn.close()
    return df


def get_user(username) -> dict:
    conn = connect()
    row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_watch(username) -> pd.DataFrame:
    """回傳和 loaders.load_watch_csv 一樣格式的表格，這樣原本的清理、分場次程式可以直接用。"""
    conn = connect()
    df = pd.read_sql_query("SELECT * FROM watch WHERE username=? ORDER BY time", conn, params=(username,))
    conn.close()
    df["time"] = pd.to_datetime(df["time"])
    df["type_name"] = df["type"].map(loaders.TYPE_NAMES).fillna("其他")
    return df


def get_eeg(username) -> pd.DataFrame:
    conn = connect()
    long = pd.read_sql_query("SELECT date, stage, metric, value FROM eeg WHERE username=?", conn,
                             params=(username,))
    conn.close()
    if long.empty:
        return pd.DataFrame()
    wide = long.pivot_table(index=["date", "stage"], columns="metric", values="value").reset_index()
    wide.columns.name = None
    wide["date"] = pd.to_datetime(wide["date"])
    wide["stage"] = pd.Categorical(wide["stage"], categories=loaders.STAGE_ORDER, ordered=True)
    return wide.sort_values(["date", "stage"]).reset_index(drop=True)


def user_summary(username) -> dict:
    clean, _ = loaders.clean_watch(get_watch(username))
    return hr_rules.summarize_user(clean, get_eeg(username))


# ---------------------------------------------------------------------------
# 3. 資料匯入（2026-12-08 起拿掉「模擬同步」：平台不再替使用者產生假資料，只收真的上傳檔案）
# ---------------------------------------------------------------------------
def import_watch_file(username, file) -> str:
    """
    上傳手錶檔案（ASUS CSV 或 Apple 健康 XML/ZIP）：只會加入還沒有的時間點，不會重複。
    來源會依副檔名分開標示，並記下匯入時間，之後才查得到「這筆資料從哪來」。
    """
    name = getattr(file, "name", str(file)).lower()
    source = SRC_APPLE_ZIP if name.endswith(".zip") else SRC_APPLE_XML if name.endswith(".xml") else SRC_ASUS_CSV
    df = loaders.load_watch_file(file)      # 讀檔失敗會在這裡就停下來，資料庫完全不會被動到
    conn = connect()
    try:
        n = _insert_watch(conn, username, df, source)
        notify(conn, username, "系統", "手錶資料已上傳",
               f"{source}：新增 {n} 筆量測（重複的時間點會自動略過）。")
        conn.commit()                        # 全部成功才「存檔」
    except Exception:
        conn.rollback()                      # 中途出錯就全部取消，不會留下一半的資料
        raise
    finally:
        conn.close()
    check_alerts(username)
    return f"{source}：新增 {n} 筆量測（共 {len(df)} 筆，其餘是已經有的資料）。"


import_watch_csv = import_watch_file   # 舊名字也還能用


def import_eeg_excel(username, file) -> str:
    """把腦波 Excel 存進某個人的帳號（訪客註冊時，把剛上傳的腦波資料一起保存）。"""
    df = loaders.load_eeg_excel(file)
    conn = connect()
    skipped = _insert_eeg(conn, username, df)
    conn.commit()
    conn.close()
    check_alerts(username)
    return f"已保存 {df['date'].nunique() - len(skipped)} 天的腦波資料。" + _skip_note(skipped)


def import_eeg_df(username, df) -> str:
    """把「已經整理成 date、stage、各指標」的腦波表格存進帳號（例如從原始 CSV 切好段的結果）。"""
    if df is None or df.empty:
        return "沒有可以保存的腦波資料。"
    conn = connect()
    skipped = _insert_eeg(conn, username, df)
    conn.commit()
    conn.close()
    check_alerts(username)
    n = df["date"].nunique() - len(skipped)
    return f"已保存 {n} 天的腦波資料。" + _skip_note(skipped)


# ---------------------------------------------------------------------------
# 精油實驗紀錄：由使用者親手記錄「什麼時候擦了什麼精油」
# ---------------------------------------------------------------------------
def add_experiment(username, oil_time, oil, amount, method, notes, before_min=30, after_min=60):
    conn = connect()
    conn.execute("INSERT INTO experiments(username,oil_time,oil,amount,method,notes,before_min,after_min,created_at) "
                 "VALUES (?,?,?,?,?,?,?,?,?)",
                 (username, pd.Timestamp(oil_time).strftime("%Y-%m-%d %H:%M:%S"), oil, amount, method, notes,
                  int(before_min), int(after_min), now_text()))
    conn.commit()
    conn.close()


def get_experiments(username) -> pd.DataFrame:
    conn = connect()
    df = pd.read_sql_query("SELECT * FROM experiments WHERE username=? ORDER BY oil_time", conn, params=(username,))
    conn.close()
    df["oil_time"] = pd.to_datetime(df["oil_time"])
    return df


def delete_experiment(username, exp_id):
    conn = connect()
    conn.execute("DELETE FROM experiments WHERE username=? AND id=?", (username, int(exp_id)))
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# 睡眠紀錄：使用者照手錶 App 的「睡眠」頁，每晚手動填一次（App 目前沒有匯出睡眠檔案的功能）
# 同一個人同一天只會有一筆；再存一次同一天「不會覆蓋」舊的（要改請先刪掉那一晚）
# ---------------------------------------------------------------------------
SLEEP_FIELDS = ["used_oil", "oil", "score", "in_bed_min", "asleep_min", "awake_min", "rem_min",
                "light_min", "deep_min", "spo2", "hr", "turns", "notes"]


def add_sleep(username, date, **fields) -> bool:
    """
    存一晚睡眠。那一天已經有紀錄就「不覆蓋」，回傳 False；存成功回傳 True。
    （填錯要改：先在「所有睡眠紀錄」刪掉那一晚，再重新存。）
    """
    conn = connect()
    day = pd.Timestamp(date).strftime("%Y-%m-%d")
    if conn.execute("SELECT 1 FROM sleep WHERE username=? AND date=?", (username, day)).fetchone():
        conn.close()
        return False
    values = [fields.get(f) for f in SLEEP_FIELDS]
    conn.execute(f"INSERT INTO sleep(username,date,{','.join(SLEEP_FIELDS)},created_at) "
                 f"VALUES (?,?,{','.join('?' * len(SLEEP_FIELDS))},?)",
                 [username, day] + values + [now_text()])
    conn.commit()
    conn.close()
    return True


def get_sleep(username) -> pd.DataFrame:
    conn = connect()
    df = pd.read_sql_query("SELECT * FROM sleep WHERE username=? ORDER BY date", conn, params=(username,))
    conn.close()
    df["date"] = pd.to_datetime(df["date"])
    return df


def delete_sleep(username, date):
    conn = connect()
    conn.execute("DELETE FROM sleep WHERE username=? AND date=?", (username, pd.Timestamp(date).strftime("%Y-%m-%d")))
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# 4. 通知
# ---------------------------------------------------------------------------
def notify(conn, to_user, category, title, body, about_user=None, dedup_key=None):
    conn.execute("INSERT OR IGNORE INTO notifications(to_user,created_at,category,title,body,about_user,dedup_key) "
                 "VALUES (?,?,?,?,?,?,?)", (to_user, now_text(), category, title, body, about_user, dedup_key))


def get_notifications(username) -> pd.DataFrame:
    conn = connect()
    df = pd.read_sql_query("SELECT * FROM notifications WHERE to_user=? ORDER BY id DESC", conn,
                           params=(username,))
    conn.close()
    return df


def mark_read(username):
    conn = connect()
    conn.execute("UPDATE notifications SET is_read=1 WHERE to_user=?", (username,))
    conn.commit()
    conn.close()


def admins():
    return get_users("admin")["username"].tolist()


# ---------------------------------------------------------------------------
# 5. 自動警示：數據「不太樂觀」就通知管理員
# ---------------------------------------------------------------------------
def check_alerts(username):
    user = get_user(username)
    summary = user_summary(username)
    last = get_watch(username)["time"].max()
    period = last.strftime("%Y-%m-%d") if pd.notna(last) else "none"
    conn = connect()
    for m in hr_rules.ALERT_METRICS:
        s = summary[m]
        if s["grade"] != hr_rules.BAD:
            continue
        info = hr_rules.METRICS[m]
        for a in admins():
            # dedup_key：同一個人、同一個指標、同一個資料日期只通知一次，避免洗版
            notify(conn, a, "警示", f"{user['name']}（{user['dept']}）的{info['label']}不太樂觀",
                   f"最近 7 天平均 {s['value']} {info['unit']}，標準：{info['rule']}",
                   about_user=username, dedup_key=f"alert:{username}:{m}:{period}")
    conn.commit()
    conn.close()


def mark_alert_handled(notification_id):
    conn = connect()
    conn.execute("UPDATE notifications SET handled=1, is_read=1 WHERE id=?", (notification_id,))
    conn.commit()
    conn.close()


def send_advice(admin, username, text):
    """管理員給員工的建議（不是醫療診斷）。"""
    a = get_user(admin)
    conn = connect()
    notify(conn, username, "專員建議", f"{a['name']} 給你的健康建議",
           text + "\n\n（本建議僅供參考，非醫療諮詢或診斷。）")
    conn.execute("UPDATE notifications SET handled=1, is_read=1 WHERE about_user=? AND category='警示'",
                 (username,))
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# 6. 修改請求：管理員不能直接改，必須員工同意
# ---------------------------------------------------------------------------
def request_change(admin, username, record_id, field, new_value, reason):
    conn = connect()
    rec = conn.execute("SELECT time, " + field + " AS v FROM watch WHERE id=? AND username=?",
                       (record_id, username)).fetchone()
    conn.execute("INSERT INTO change_requests(username,requested_by,created_at,record_id,record_time,field,"
                 "old_value,new_value,reason,status) VALUES (?,?,?,?,?,?,?,?,?, '待同意')",
                 (username, admin, now_text(), record_id, rec["time"], field, rec["v"], new_value, reason))
    a = get_user(admin)
    notify(conn, username, "修改請求", f"{a['name']} 想修改你的一筆資料，需要你同意",
           f"{rec['time']} 的{FIELD_NAMES[field]}：{rec['v']} → {new_value}。原因：{reason}")
    conn.commit()
    conn.close()


def get_requests(username=None, status=None) -> pd.DataFrame:
    conn = connect()
    q, params = "SELECT * FROM change_requests WHERE 1=1", []
    if username:
        q += " AND username=?"
        params.append(username)
    if status:
        q += " AND status=?"
        params.append(status)
    df = pd.read_sql_query(q + " ORDER BY id DESC", conn, params=params)
    conn.close()
    return df


def decide_request(request_id, approve: bool):
    """員工按「同意」或「拒絕」。同意才會真的改資料，改完通知員工本人和管理員。"""
    conn = connect()
    r = conn.execute("SELECT * FROM change_requests WHERE id=?", (request_id,)).fetchone()
    if r is None or r["status"] != "待同意":
        conn.close()
        return
    field_name = FIELD_NAMES[r["field"]]
    if approve:
        conn.execute(f"UPDATE watch SET {r['field']}=?, source=source || '（已修改）' WHERE id=?",
                     (r["new_value"], r["record_id"]))
        conn.execute("UPDATE change_requests SET status='已同意並修改', decided_at=? WHERE id=?",
                     (now_text(), request_id))
        notify(conn, r["username"], "資料已修改", "你的資料已依你的同意完成修改",
               f"{r['record_time']} 的{field_name}：{r['old_value']} → {r['new_value']}（修改人：{r['requested_by']}）")
        notify(conn, r["requested_by"], "系統", "員工已同意修改",
               f"{r['username']} 同意了 {r['record_time']} {field_name} 的修改，資料已更新。")
    else:
        conn.execute("UPDATE change_requests SET status='已拒絕', decided_at=? WHERE id=?",
                     (now_text(), request_id))
        notify(conn, r["requested_by"], "系統", "員工拒絕了修改請求",
               f"{r['username']} 拒絕了 {r['record_time']} {field_name} 的修改，資料維持原樣。")
    conn.commit()
    conn.close()
