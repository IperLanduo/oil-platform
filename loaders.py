"""
loaders.py：負責「讀檔」和「清理資料」。

這個檔案不畫圖、不做網頁，只做一件事：
把 ASUS Watch 的 CSV 和腦電波的 Excel，變成整齊的表格（pandas DataFrame）。

小知識：DataFrame 就像 Excel 的一張工作表，有欄（column）有列（row）。
"""

import re
import io
import zipfile
import datetime as dt
import xml.etree.ElementTree as ET

import pandas as pd
import openpyxl


# ---------------------------------------------------------------------------
# 第一部分：ASUS Watch 血壓 CSV
# ---------------------------------------------------------------------------

# CSV 的欄位名稱長這樣：「收縮壓 (Sys)」。我們取括號裡的英文，換成簡短好打的名字。
WATCH_COLUMN_NAMES = {
    "Time": "time",            # 量測時間
    "DeviceId": "device",      # 手錶編號
    "Type": "type",            # 量測類型：129 = 手錶自動量（約每小時一次），1 = 手動量
    "Sys": "sys",              # 收縮壓（mmHg）
    "Dia": "dia",              # 舒張壓（mmHg）
    "HR": "hr",                # 心跳（次/分）
    "deStressIndex": "stress",  # 手錶算的壓力指數
    "RMSSD": "rmssd",          # 心率變異度（越高通常代表越放鬆）
}

TYPE_NAMES = {129: "自動量測（約每小時）", 1: "手動量測"}


def load_watch_csv(file) -> pd.DataFrame:
    """讀一個 ASUS Watch 血壓 CSV，回傳整理好欄位名稱的表格。"""
    # encoding="utf-8-sig"：這個 CSV 開頭有一個看不見的 BOM 字元，用這個設定才不會讀錯。
    try:
        df = pd.read_csv(file, encoding="utf-8-sig")
    except pd.errors.EmptyDataError:
        raise ValueError("檔案是空的。")
    except UnicodeDecodeError:
        raise ValueError("檔案的文字編碼讀不懂，請確認是 ASUS 匯出的 CSV（UTF-8）。")

    new_names = {}
    for col in df.columns:
        found = re.search(r"\(([^)]+)\)", col)          # 找括號裡的字，例如 "Sys"
        key = found.group(1).strip() if found else col.strip()
        new_names[col] = WATCH_COLUMN_NAMES.get(key, key)
    df = df.rename(columns=new_names)

    # 檢查必要的欄位都在：少了任何一個，就用白話說「少了哪個」，而不是丟出看不懂的錯誤
    missing = [c for c in ["time", "type", "sys", "dia", "hr", "stress", "rmssd"] if c not in df]
    if missing:
        raise ValueError("CSV 少了這些欄位：" + "、".join(missing) + "。請確認是 ASUS 匯出的血壓 CSV。")
    if df.empty:
        raise ValueError("檔案裡只有標題，沒有任何量測資料。")
    if "device" not in df:
        df["device"] = "ASUS"

    df["time"] = pd.to_datetime(df["time"], errors="coerce")   # 文字 → 真正的時間；看不懂的日期變成空白
    if df["time"].isna().all():
        raise ValueError("「時間」欄位的日期格式看不懂。")
    df = df.dropna(subset=["time"])                             # 只丟掉日期壞掉的那幾列
    for col in ["type", "sys", "dia", "hr", "stress", "rmssd"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")  # 空白會變成 NaN（代表「沒有值」）
    df["type_name"] = df["type"].map(TYPE_NAMES).fillna("其他")
    return df.sort_values("time").reset_index(drop=True)


# ---------------------------------------------------------------------------
# 第一部分之二：Apple「健康」App 匯出的 XML（export.xml，或整包 export.zip）
# ---------------------------------------------------------------------------
# iPhone「健康」App → 右上角頭像 →「輸出所有健康資料」，會得到 export.zip，
# 裡面的 apple_health_export/export.xml 就是所有資料。
#
# XML 是什麼？一種「用標籤把資料包起來」的文字格式，長得像這樣：
#   <Record type="HKQuantityTypeIdentifierHeartRate" startDate="2026-11-20 10:00:00 +0800" value="72"/>
# 意思是：一筆紀錄，種類是心跳，時間是…，數值是 72。
#
# 我們只拿平台用得到的兩種：
#   血壓：<Correlation type="HKCorrelationTypeIdentifierBloodPressure"> 裡面包著收縮壓、舒張壓兩筆
#   心跳：HKQuantityTypeIdentifierHeartRate
# Apple 的心率變異度是 SDNN，跟 ASUS 的 RMSSD 是「不同的算法」，標準也不同，
# 所以不硬塞進 RMSSD 欄位（硬塞會讓等級判斷變得不準）。

APPLE_HR = "HKQuantityTypeIdentifierHeartRate"
APPLE_SYS = "HKQuantityTypeIdentifierBloodPressureSystolic"
APPLE_DIA = "HKQuantityTypeIdentifierBloodPressureDiastolic"
APPLE_BP = "HKCorrelationTypeIdentifierBloodPressure"


def _apple_time(text):
    """'2026-11-20 10:00:00 +0800' → 當地時間 2026-11-20 10:00:00（去掉 +0800 時區）。"""
    return pd.to_datetime(text, format="%Y-%m-%d %H:%M:%S %z").tz_localize(None)


def _device_name(elem):
    """
    sourceName 常常只寫「藍牙裝置」，真正的手錶名字藏在 device 欄位裡，例如
    device="<<HKDevice: ...>, name:ASUS VivoWatch 6, manufacturer:ASUS, ...>"
    有的話就把「ASUS VivoWatch 6」抓出來，沒有就用 sourceName。
    """
    found = re.search(r"name:([^,>]+)", elem.get("device") or "")
    return found.group(1).strip() if found else elem.get("sourceName", "Apple 健康")


def _open_xml(file):
    """接受 export.xml 或 export.zip。是 zip 的話，自動從裡面找出 export.xml。"""
    name = getattr(file, "name", str(file)).lower()
    if name.endswith(".zip"):
        try:
            z = zipfile.ZipFile(file)
        except zipfile.BadZipFile:
            raise ValueError("ZIP 檔案壞掉了或不是真正的 ZIP，請重新匯出一次。")
        # 主檔案的名字會跟著手機語言變：英文是 export.xml，中文是「輸出.xml」。
        # 另外還有一個 export_cda.xml（醫療文件格式，用不到）。
        # 所以規則是：排除 _cda.xml 之後，挑「最大的那個 .xml」，那就是主檔案。
        inner = [i for i in z.infolist()
                 if i.filename.lower().endswith(".xml") and not i.filename.lower().endswith("_cda.xml")]
        if not inner:
            raise ValueError("ZIP 裡找不到健康資料的 XML，請確認是 Apple「健康」App 匯出的檔案。")
        return z.open(max(inner, key=lambda i: i.file_size).filename)
    return file


def _iter_xml(file):
    """一邊讀一邊交出 XML 的每個標籤；XML 格式壞掉時，換成看得懂的錯誤訊息。"""
    try:
        yield from ET.iterparse(_open_xml(file), events=("start", "end"))
    except ET.ParseError as e:
        raise ValueError(f"XML 檔案格式壞掉了（可能沒下載完整）：{e}")


def load_apple_health_xml(file) -> pd.DataFrame:
    """讀 Apple 健康的 export.xml / export.zip，回傳和 load_watch_csv 一樣格式的表格。"""
    hr_rows, bp_rows = [], []
    seen_root = False
    in_bp = False          # 現在是不是在 <Correlation 血壓> 裡面
    # iterparse：一邊讀一邊處理，不會一次把整個檔案塞進記憶體
    # （Apple 匯出的檔案常常幾十到幾百 MB）。
    for event, elem in _iter_xml(file):
        if event == "start":
            if not seen_root:
                seen_root = True
                if elem.tag != "HealthData":
                    raise ValueError("這不是 Apple「健康」App 匯出的 XML（最外層不是 HealthData）。"
                                     "如果是其他 App 的 XML，請把檔案傳給開發者加上支援。")
            elif elem.tag == "Correlation" and elem.get("type") == APPLE_BP:
                in_bp = True
            continue
        if elem.tag == "Correlation" and elem.get("type") == APPLE_BP:
            vals = {r.get("type"): r.get("value") for r in elem.findall("Record")}
            if APPLE_SYS in vals and APPLE_DIA in vals:
                bp_rows.append({"time": _apple_time(elem.get("startDate")),
                                "device": _device_name(elem),
                                "sys": float(vals[APPLE_SYS]), "dia": float(vals[APPLE_DIA])})
            in_bp = False
            elem.clear()
        elif elem.tag == "Record" and not in_bp:
            # 血壓裡面的 Record 要留到整個 Correlation 讀完才處理，其他的讀完就丟掉，節省記憶體
            if elem.get("type") == APPLE_HR:
                hr_rows.append({"time": _apple_time(elem.get("startDate")), "hr": float(elem.get("value")),
                                "device": _device_name(elem)})
            elem.clear()
        elif elem.tag in ("Workout", "ActivitySummary", "ClinicalRecord", "Correlation"):
            elem.clear()

    hr = pd.DataFrame(hr_rows, columns=["time", "hr", "device"])
    bp = pd.DataFrame(bp_rows, columns=["time", "device", "sys", "dia"])
    if hr.empty and bp.empty:
        raise ValueError("檔案裡沒有找到血壓或心跳的紀錄。")

    # 血壓：每一筆當作「手動量測」（Type=1），這樣「精油使用前後」才能分出一場一場的實驗。
    # 心跳欄位：找前後 5 分鐘內最近的一筆心跳填進去。
    bp = bp.sort_values("time").drop_duplicates("time")
    if not bp.empty and not hr.empty:
        bp = pd.merge_asof(bp, hr.sort_values("time")[["time", "hr"]], on="time",
                           direction="nearest", tolerance=pd.Timedelta(minutes=5))
    bp["type"] = 1

    # 心跳：Apple Watch 可能幾分鐘就記一筆，太多了。
    # 改成「每小時平均一筆」，當作「自動量測」（Type=129），跟 ASUS 手錶約每小時一次差不多。
    if not hr.empty:
        hourly = (hr.assign(time=hr["time"].dt.floor("h"))
                    .groupby("time").agg(hr=("hr", "mean"), device=("device", "first")).reset_index())
        hourly["hr"] = hourly["hr"].round(0)
        hourly["type"] = 129
        hourly = hourly[~hourly["time"].isin(bp["time"])]   # 同一時間已經有血壓那筆就不重複
    else:
        hourly = pd.DataFrame(columns=["time", "hr", "device", "type"])

    df = pd.concat([bp, hourly], ignore_index=True)
    # 如果其中一邊是空的（例如完全沒有血壓），合併後「時間」欄會變成普通文字格式，
    # 後面算「每天平均」時就會出錯。所以這裡再明確轉一次成時間格式。
    df["time"] = pd.to_datetime(df["time"])
    for col in ["sys", "dia", "hr", "stress", "rmssd"]:
        if col not in df:
            df[col] = float("nan")
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["type"] = df["type"].astype(int)
    df["type_name"] = df["type"].map(TYPE_NAMES).fillna("其他")
    return df.sort_values("time").reset_index(drop=True)


def load_watch_file(file) -> pd.DataFrame:
    """看副檔名決定怎麼讀：.csv → ASUS 手錶；.xml / .zip → Apple 健康。"""
    name = getattr(file, "name", str(file)).lower()
    if name.endswith((".xml", ".zip")):
        return load_apple_health_xml(file)
    return load_watch_csv(file)


def clean_watch(df: pd.DataFrame, drop_invalid_hrv: bool = True):
    """
    把不可靠的量測挑出來。回傳 (乾淨的資料, 被移除的資料)。
    被移除的資料會多一欄 reason，寫明為什麼被移除，讓你可以自己檢查。
    """
    reasons = pd.Series("", index=df.index)

    if drop_invalid_hrv:
        # 範例檔裡有些列：壓力指數是空白、RMSSD 是 0。
        # RMSSD 是 0 在真人身上幾乎不可能，通常代表這次量測失敗（例如手沒放好）。
        # （ASUS 的資料裡，壓力指數空白的列 RMSSD 一定是 0，所以只看 RMSSD=0 就夠了。
        #   這樣其他 App 的資料本來就沒有壓力指數，也不會被誤刪。）
        bad = df["rmssd"] <= 0
        reasons[bad] += "RMSSD=0、壓力指數空白（量測可能失敗）；"

    # 生理上不合理的數字（例如收縮壓 300）也剔除。
    reasons[(df["sys"] < 70) | (df["sys"] > 220)] += "收縮壓超出 70–220；"
    reasons[(df["dia"] < 30) | (df["dia"] > 140)] += "舒張壓超出 30–140；"
    reasons[(df["hr"] < 30) | (df["hr"] > 220)] += "心跳超出 30–220；"

    removed = df[reasons != ""].copy()
    removed["reason"] = reasons[reasons != ""]
    clean = df[reasons == ""].copy()
    return clean.reset_index(drop=True), removed.reset_index(drop=True)


def find_sessions(raw: pd.DataFrame, clean: pd.DataFrame, gap_minutes: int = 30) -> pd.DataFrame:
    """
    找出「一次實驗」。
    觀察範例檔：手動量測（Type=1）總是一群一群出現，每群約 6 筆、每筆間隔約 10 分鐘，
    很像「擦精油前量一次，擦完後再量好幾次」。
    規則：手動量測之間如果隔超過 gap_minutes 分鐘，就算新的一場。

    為什麼要同時給 raw（原始）和 clean（清理後）？
    分場次要用「原始」資料，因為失敗的量測也代表「那時候有人在量」，
    如果先刪掉它們，時間空隙會變大，一場實驗可能被誤切成兩場。
    分好場次之後，才只留下清理後的那些筆，再重新數「第幾筆」。

    回傳的表格多了：session（第幾場）、order（這場的第幾筆有效量測，從 0 開始）、
    minutes（距離這場第一筆有效量測幾分鐘）。
    """
    m = raw[raw["type"] == 1].sort_values("time").copy()
    if m.empty:
        return m.assign(session=[], order=[], minutes=[])
    new_session = m["time"].diff() > pd.Timedelta(minutes=gap_minutes)
    m["session"] = new_session.cumsum() + 1
    m = m[m["time"].isin(clean.loc[clean["type"] == 1, "time"])]   # 只留有效量測
    m["session"] = m["session"].rank(method="dense").astype(int)  # 場次重新編號成 1, 2, 3...
    m["order"] = m.groupby("session").cumcount()
    first_time = m.groupby("session")["time"].transform("min")
    m["minutes"] = (m["time"] - first_time).dt.total_seconds() / 60
    return m.reset_index(drop=True)


def sessions_from_experiments(clean: pd.DataFrame, experiments: pd.DataFrame) -> pd.DataFrame:
    """
    用「使用者親手記錄的擦精油時間」來分擦前／擦後，而不是靠「第幾筆」去猜。

    experiments 每一列是一次實驗，需要欄位：
        oil_time（擦精油的時間）、before_min（擦前幾分鐘內的量測算「擦前」）、after_min（擦後幾分鐘內算「擦後」）
    規則：
        擦精油前 before_min 分鐘內的量測 → 擦前
        擦精油後 after_min 分鐘內的量測 → 擦後
        其他時間的量測 → 不算進這次實驗

    回傳的表格跟 find_sessions 一樣有 session、order、minutes，另外多一欄「階段」。
    minutes 是「距離擦精油幾分鐘」（擦前是負數）。
    """
    cols = list(clean.columns) + ["session", "order", "minutes", "階段"]
    if clean.empty or experiments is None or len(experiments) == 0:
        return pd.DataFrame(columns=cols)
    parts = []
    for i, e in enumerate(experiments.sort_values("oil_time").itertuples(), start=1):
        t0 = pd.Timestamp(e.oil_time)
        before = clean[(clean["time"] >= t0 - pd.Timedelta(minutes=int(e.before_min))) & (clean["time"] < t0)]
        after = clean[(clean["time"] >= t0) & (clean["time"] <= t0 + pd.Timedelta(minutes=int(e.after_min)))]
        part = pd.concat([before.assign(階段="擦前"), after.assign(階段="擦後")])
        part = part.assign(session=i, minutes=(part["time"] - t0).dt.total_seconds() / 60)
        parts.append(part)
    out = pd.concat(parts).sort_values(["session", "time"]).reset_index(drop=True)
    out["order"] = out.groupby("session").cumcount()
    return out


def label_by_periods(df: pd.DataFrame, periods: pd.DataFrame) -> pd.Series:
    """
    periods 是你在網頁上填的表格，每一列有「開始」「結束」「標籤」。
    這個函式幫每一筆量測找到它落在哪個時段，回傳對應的標籤；都沒落到就是「未標記」。
    """
    labels = pd.Series("未標記", index=df.index)
    for _, p in periods.dropna(subset=["開始", "結束"]).iterrows():
        inside = (df["time"] >= pd.Timestamp(p["開始"])) & (df["time"] <= pd.Timestamp(p["結束"]))
        labels[inside] = p.get("標籤") or "有用精油"
    return labels


# ---------------------------------------------------------------------------
# 第二部分：腦電波（EEG）整理好的 Excel
# ---------------------------------------------------------------------------

STAGE_ORDER = ["pre", "0 min", "5 min", "10 min", "15 min", "20 min", "25 min"]


def _normalize_stage(text: str):
    """把 'pre'、'post-0 min'、'Pre'、'0 min' 這些寫法統一成 STAGE_ORDER 裡的樣子。"""
    t = str(text).strip().lower()
    if t == "pre":
        return "pre"
    found = re.search(r"(\d+)\s*min", t)
    if found:
        return f"{int(found.group(1))} min"
    return None


def load_eeg_excel(file) -> pd.DataFrame:
    """
    讀「數據整理」那種格式的 Excel（像範例檔的「工作表3」）：
        一個日期
        一列標題：Attention, Meditation, Pressure, Delta, ...
        幾列資料：pre, post-0 min, post-5 min, ...
        下一個日期 ... 一直重複

    回傳「長格式」表格，每一列 = 某一天、某個階段、所有腦波指標。
    """
    wb = openpyxl.load_workbook(file, data_only=True)  # data_only=True：讀公式算出來的值
    best = pd.DataFrame()
    for ws in wb.worksheets:                            # 每張工作表都試試看，取讀到最多資料的那張
        rows = []
        current_date, header = None, None
        for row in ws.iter_rows(values_only=True):
            cells = list(row)
            dates = [c for c in cells if isinstance(c, (dt.datetime, dt.date))]
            if dates:                                    # 這列有日期 → 換到新的一天
                current_date, header = pd.Timestamp(dates[0]).normalize(), None
                continue
            if "Attention" in cells:                     # 這列是標題
                header = {i: str(c).strip() for i, c in enumerate(cells) if isinstance(c, str)}
                continue
            if current_date is None or header is None:
                continue
            stage = next((_normalize_stage(c) for c in cells if isinstance(c, str) and _normalize_stage(c)), None)
            if stage is None:
                continue
            record = {"date": current_date, "stage": stage}
            for i, name in header.items():
                if i < len(cells) and isinstance(cells[i], (int, float)):
                    record[name] = float(cells[i])
            if len(record) > 2:
                rows.append(record)
        sheet_df = pd.DataFrame(rows)
        if len(sheet_df) > len(best):
            best = sheet_df

    if best.empty:
        raise ValueError("在這個 Excel 裡找不到「日期 → 標題列(含 Attention) → pre/post 資料」的格式。")
    best["stage"] = pd.Categorical(best["stage"], categories=STAGE_ORDER, ordered=True)
    return best.sort_values(["date", "stage"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# 第三部分：腦波儀直接匯出的「原始」CSV（一秒一列）
# ---------------------------------------------------------------------------
# 跟上面的 Excel 不一樣：Excel 是別人整理好的「擦前、擦後 0/5/10/15/20 分鐘」平均；
# 原始 CSV 是腦波儀每秒寫一列，裡面「沒有寫什麼時候擦精油」，所以要使用者告訴我們擦油時間。
#
# 檔案第一列長這樣：
#   Time,Good Signal(0~100),Attention,Meditation,Pressure,Delta,Theta,Low Alpha,...
# Time 的寫法是 2026/11/26_00:00:04（日期和時間中間用底線連起來）。

EEG_METRICS = ["Attention", "Meditation", "Pressure", "Delta", "Theta", "Low Alpha", "High Alpha",
               "Low Beta", "High Beta", "Low Gamma", "High Gamma"]

GOOD_SIGNAL = 100   # 訊號分數 100 才算「電極貼好」；0 代表根本沒碰到頭，那時候的數字都不能用


def load_eeg_raw_csv(file) -> pd.DataFrame:
    """讀腦波儀原始 CSV，回傳每秒一列的表格：time、signal、各腦波指標。"""
    df = pd.read_csv(file)
    df.columns = [str(c).strip() for c in df.columns]
    signal_col = next((c for c in df.columns if c.lower().startswith("good signal")), None)
    if "Time" not in df.columns or signal_col is None or "Meditation" not in df.columns:
        raise ValueError("這不像腦波儀原始 CSV：找不到 Time、Good Signal、Meditation 這幾個欄位。")
    df = df.rename(columns={"Time": "time", signal_col: "signal"})
    # 把「2026/11/26_00:00:04」的底線換成空白，pandas 就看得懂
    df["time"] = pd.to_datetime(df["time"].astype(str).str.replace("_", " ", regex=False), errors="coerce")
    df = df.dropna(subset=["time"])
    keep = ["time", "signal"] + [c for c in EEG_METRICS if c in df.columns]
    for c in keep[1:]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df[keep].sort_values("time").reset_index(drop=True)


def clean_eeg_raw(raw: pd.DataFrame, min_signal: int = GOOD_SIGNAL):
    """只留下訊號夠好的列。回傳 (乾淨的資料, 品質報告字典)。"""
    good = raw[raw["signal"] >= min_signal].reset_index(drop=True)
    report = {
        "總列數": len(raw),
        "可用列數": len(good),
        "丟掉列數": len(raw) - len(good),
        "開始": raw["time"].min(),
        "結束": raw["time"].max(),
        "可用開始": good["time"].min() if len(good) else None,
        "可用結束": good["time"].max() if len(good) else None,
    }
    return good, report


# 實驗流程（Akoi 2026-12-08 提供）：
#   戴上腦波儀後的前 5 分鐘：還沒用精油 → 「擦前」，納入分析
#   擦油後 0～5 分鐘：正在用精油、頭會動，訊號不穩 → 不納入
#   擦油後 5～30 分鐘：開始檢測 → 「擦後」，納入分析
# 所以「擦油時間」= 開始記錄後第 5 分鐘。
PROTOCOL_PRE_MIN = 5      # 擦前看幾分鐘
PROTOCOL_SKIP_MIN = 5     # 擦油後前幾分鐘不算
PROTOCOL_AFTER_MIN = 30   # 擦油後看到第幾分鐘


def protocol_oil_time(raw: pd.DataFrame) -> pd.Timestamp:
    """照實驗流程推算擦油時間：腦波儀開始記錄的時間 + 5 分鐘。"""
    return raw["time"].min() + pd.Timedelta(minutes=PROTOCOL_PRE_MIN)


def eeg_raw_to_stages(good: pd.DataFrame, oil_time, pre_minutes: int = PROTOCOL_PRE_MIN,
                      skip_minutes: int = PROTOCOL_SKIP_MIN, after_minutes: int = PROTOCOL_AFTER_MIN,
                      step_minutes: int = 5, min_rows: int = 30) -> pd.DataFrame:
    """
    依「擦精油的時間」把一秒一列的腦波切成幾段，每段算一個代表值，
    變成跟 load_eeg_excel 一樣的格式（date、stage、各指標），平台其他畫面就能直接用。

    分段方式（預設照實驗流程，假設 00:05 擦油）：
        pre    = 00:00～00:05（擦前 5 分鐘）
        （00:05～00:10 正在擦油，不算）
        5 min  = 00:10～00:15
        10 min = 00:15～00:20
        ……一直到 25 min = 00:30～00:35（擦油後第 30 分鐘為止）

    代表值用「中位數」而不是平均：腦波數字偶爾會突然跳到幾百萬（雜訊），
    平均會被這種怪數字拉走，中位數（排序後正中間那個）比較不受影響。
    一段裡可用的秒數少於 min_rows（預設 30 秒）就不算，避免只有幾秒資料就下結論。
    """
    oil = pd.Timestamp(oil_time)
    metrics = [c for c in EEG_METRICS if c in good.columns]
    windows = [("pre", oil - pd.Timedelta(minutes=pre_minutes), oil)]
    for k in range(skip_minutes, after_minutes, step_minutes):
        start = oil + pd.Timedelta(minutes=k)
        windows.append((f"{k} min", start, start + pd.Timedelta(minutes=step_minutes)))

    rows = []
    for stage, start, end in windows:
        part = good[(good["time"] >= start) & (good["time"] < end)]
        if len(part) < min_rows:
            continue
        record = {"date": oil.normalize(), "stage": stage}
        record.update(part[metrics].median().to_dict())
        rows.append(record)
    if not rows:
        return pd.DataFrame(columns=["date", "stage"] + metrics)
    out = pd.DataFrame(rows)
    out["stage"] = pd.Categorical(out["stage"], categories=STAGE_ORDER, ordered=True)
    return out.sort_values("stage").reset_index(drop=True)


def is_eeg_raw_csv(file) -> bool:
    """看檔名判斷：.csv 就當成腦波原始檔，.xlsx 就當成整理好的 Excel。"""
    return str(getattr(file, "name", file)).lower().endswith(".csv")
