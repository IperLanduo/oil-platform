"""
health_rules.py：健康等級的「標準」和「建議」。

這個檔案不畫圖、不碰資料庫，只回答一個問題：
「某個數字算 優、一般，還是 不太樂觀？如果不好，可以建議做什麼？」

把標準集中寫在這裡的好處：以後要改標準（例如換成別的指引），只改這一個檔案就好。

⚠️ 重要：這些等級只是「一般參考值」，用來幫忙看懂數字，
   不是醫療診斷。手錶的血壓是「估算值」，不等於醫療用血壓計。
"""

import pandas as pd

GOOD, OK, BAD = "優", "一般", "不太樂觀"
# REF「僅供參考」：有數字，但量測情境不適合直接套用標準（例如沒有安靜時的心跳），所以不分級
REF = "僅供參考"
GRADE_COLOR = {GOOD: "#1baf7a", OK: "#e0a100", BAD: "#d64545", "無資料": "#b8b7b2", REF: "#8a8984"}
GRADE_EMOJI = {GOOD: "🟢", OK: "🟡", BAD: "🔴", "無資料": "⚪", REF: "🔘"}
GRADE_ORDER = [GOOD, OK, BAD, REF, "無資料"]

DISCLAIMER = ("⚠️ 以下等級為一般族群的參考值，僅供自我健康管理參考，"
              "**不是醫療診斷**。手錶血壓、HRV、腦波放鬆度都是裝置演算法算出的估算值，"
              "會受量測姿勢、時段和個人差異影響。這些門檻尚待合格醫療／健康專業人員確認。"
              "若身體不適或數值持續偏高，請諮詢醫師。")

# ---------------------------------------------------------------------------
# 每個指標的「標準」。
#   label：畫面上顯示的名字
#   unit：單位
#   bands：畫圖時背景要塗的顏色區間 (下限, 上限, 等級)
#   source：這個標準是從哪裡來的（評審問起時可以回答）
#   explain：用白話說這個數字代表什麼
# ---------------------------------------------------------------------------
METRICS = {
    "bp": {
        "label": "血壓", "unit": "mmHg",
        "explain": "血壓是心臟把血推出去時，血管受到的壓力。上面的數字叫收縮壓、下面叫舒張壓。長期偏高會增加心血管疾病風險。",
        "rule": "優：收縮壓 < 120 且 舒張壓 < 80｜一般：收縮壓 120–129 且 舒張壓 < 80｜不太樂觀：收縮壓 ≥ 130 或 舒張壓 ≥ 80",
        "bands": [(0, 120, GOOD), (120, 130, OK), (130, 250, BAD)],   # 以收縮壓畫背景
        "source": "2022 台灣高血壓治療指引（台灣心臟學會、台灣高血壓學會）；2017 ACC/AHA 高血壓指引",
    },
    "hr": {
        "label": "安靜心跳", "unit": "次/分",
        "explain": "心臟每分鐘跳幾下。安靜時心跳較低，通常代表心肺比較有效率；長期偏快可能和壓力、睡眠不足、缺乏運動有關。"
                   "注意：這個標準是給「安靜坐著時」的心跳用的，所以只拿「手動量測」（坐好才量）來分級；"
                   "走路、運動時的心跳本來就會比較高，全天平均不能直接套用這個標準。",
        "rule": "以安靜坐著時的手動量測判斷｜優：50–80｜一般：80–100｜不太樂觀：> 100 或 < 50",
        "bands": [(0, 50, BAD), (50, 80, GOOD), (80, 100, OK), (100, 250, BAD)],
        "source": "美國心臟協會 AHA（成人安靜心跳 60–100 為正常範圍）；Zhang 等 2016 CMAJ 統合分析（安靜心跳 > 80 死亡風險上升）",
    },
    "rmssd": {
        "label": "心率變異度 HRV（RMSSD）", "unit": "ms",
        "explain": "心跳和心跳之間的時間不是完全一樣，RMSSD 就是在量「變化有多大」。變化大通常代表身體比較放鬆、副交感神經比較活躍；壓力大或疲勞時會變小。",
        "rule": "優：≥ 40｜一般：20–39｜不太樂觀：< 20（會隨年齡下降、個人差異很大，建議看「和自己過去比」）",
        "bands": [(0, 20, BAD), (20, 40, OK), (40, 300, GOOD)],
        "source": "Nunan 等 2010《Pacing Clin Electrophysiol》健康成人短時 HRV 常模（RMSSD 平均約 42 ms，範圍 19–75）；Shaffer & Ginsberg 2017",
    },
    "meditation": {
        "label": "腦波放鬆度（Meditation）", "unit": "分（0–100）",
        "explain": "BrainLink 腦波儀依腦波算出的「放鬆程度」分數，0 到 100。越高代表大腦越平靜、越放鬆。"
                   "這是廠商演算法給的分數，不是臨床醫學指標。",
        "rule": "優：≥ 60｜一般：40–59｜不太樂觀：< 40",
        "bands": [(0, 40, BAD), (40, 60, OK), (60, 101, GOOD)],
        "source": "NeuroSky eSense 說明文件（40–60 為中性，60 以上為放鬆程度偏高，40 以下為偏低）",
    },
}

# 有哪些指標可以觸發「自動通知管理員」
ALERT_METRICS = ["bp", "hr", "rmssd", "meditation"]


def grade_bp(sys, dia):
    if pd.isna(sys) or pd.isna(dia):
        return "無資料"
    if sys >= 130 or dia >= 80:
        return BAD
    if sys >= 120:
        return OK
    return GOOD


def grade_value(metric, value):
    """除了血壓以外，其他指標都是「看數字落在哪個區間」。"""
    if value is None or pd.isna(value):
        return "無資料"
    for low, high, grade in METRICS[metric]["bands"]:
        if low <= value < high:
            return grade
    return "無資料"


# ---------------------------------------------------------------------------
# 建議：依「指標 + 等級」給出白話的改善方向
# ---------------------------------------------------------------------------
ADVICE = {
    "bp": {
        GOOD: ["目前血壓在理想範圍，繼續保持現在的生活習慣。"],
        OK: ["飲食少鹽（少吃加工食品、湯汁不要喝完）。",
             "每週累積 150 分鐘的中等強度運動，例如快走、騎腳踏車。",
             "規律作息，盡量每天固定時間睡覺、起床。"],
        BAD: ["連續幾天在同一時間、安靜坐好後再量一次，確認是不是真的偏高。",
              "少鹽、少喝酒、不抽菸，多吃蔬菜水果（可參考 DASH 飲食）。",
              "每週累積 150 分鐘中等強度運動。",
              "若多次量到 ≥ 130/80，建議找醫師確認。"],
    },
    "hr": {
        GOOD: ["心跳在理想範圍，維持規律運動和睡眠。"],
        OK: ["每天安排 20–30 分鐘輕運動（快走、伸展），幫助心肺變得更有效率。",
             "減少咖啡因、能量飲料。", "睡前做幾分鐘慢呼吸（吸 4 秒、吐 6 秒）。"],
        BAD: ["先確認量測時是不是剛運動、喝咖啡或情緒緊張。",
              "若安靜時仍常常超過 100 或低於 50，並伴隨頭暈、心悸，請找醫師檢查。",
              "規律作息、避免熬夜。"],
    },
    "rmssd": {
        GOOD: ["身體放鬆程度良好，繼續保持。"],
        OK: ["保持 7–8 小時睡眠。", "每天做 5 分鐘慢呼吸或冥想。", "工作中每小時起來走動、伸展一下。"],
        BAD: ["HRV 偏低常見於壓力大、睡不好、太累的時候，先檢視最近的作息。",
              "安排固定的放鬆時間（散步、聽音樂、使用喜歡的香氛）。",
              "避免睡前喝酒、滑手機。"],
    },
    "meditation": {
        GOOD: ["大腦放鬆程度良好。"],
        OK: ["工作之間安排短暫休息，閉眼深呼吸 1–2 分鐘。", "嘗試在安靜環境中使用香氛放鬆。"],
        BAD: ["近期大腦放鬆程度偏低，可能壓力較大。",
              "每天找 10 分鐘做放鬆練習（冥想、伸展、慢呼吸）。",
              "必要時可找公司健康管理專員聊聊。"],
    },
}


def _bad_count(metric, values: pd.Series, dia: pd.Series = None) -> int:
    """數一數：個別量測裡，有幾筆落在「不太樂觀」範圍。平均值可能把偶爾的異常蓋掉，所以另外列出來。"""
    if metric == "bp":
        return int(((values >= 130) | (dia >= 80)).sum())
    return int(sum(grade_value(metric, v) == BAD for v in values.dropna()))


def summarize_user(watch_clean: pd.DataFrame, eeg: pd.DataFrame, days: int = 7, baseline_days: int = 30) -> dict:
    """
    算出一個人「最近 days 天」每個指標的平均，並給等級。
    回傳：{指標: {"value": 顯示用文字, "num": 數字, "grade": 等級,
                  "n": 用了幾筆, "n_bad": 其中幾筆落在不太樂觀, "basis": 用哪些資料算的,
                  "baseline": 個人基準（過去 baseline_days 天平均）}}

    為什麼用「最近 7 天平均」？單一次量測容易受當下狀況影響（剛爬樓梯、剛喝咖啡），
    看一週平均比較能代表最近的狀態。
    但平均會把偶爾的異常蓋掉，所以同時回傳「幾筆偏高/偏低」，畫面上一起顯示。
    """
    out = {}
    if not watch_clean.empty:
        end = watch_clean["time"].max()
        recent = watch_clean[watch_clean["time"] > end - pd.Timedelta(days=days)]
        base = watch_clean[watch_clean["time"] > end - pd.Timedelta(days=baseline_days)]
    else:
        recent = base = watch_clean

    # 血壓：手錶自動、手動量測都可以用（血壓本來就要坐著量）
    bp = recent.dropna(subset=["sys", "dia"])
    sys_m, dia_m = bp["sys"].mean(), bp["dia"].mean()
    out["bp"] = {"num": sys_m, "value": "—" if pd.isna(sys_m) else f"{sys_m:.0f}/{dia_m:.0f}",
                 "grade": grade_bp(sys_m, dia_m), "n": len(bp), "n_bad": _bad_count("bp", bp["sys"], bp["dia"]),
                 "basis": f"最近 {days} 天所有血壓量測", "baseline": None}

    # 心跳：只拿「手動量測」（坐好才量 → 接近安靜心跳）來分級。
    # 如果完全沒有手動量測（例如只有 Apple 健康同步過來的全天心跳），顯示平均但不分級。
    manual = recent[(recent["type"] == 1)]["hr"].dropna() if "type" in recent else pd.Series(dtype=float)
    if len(manual):
        hr_m = manual.mean()
        out["hr"] = {"num": hr_m, "value": f"{hr_m:.0f}", "grade": grade_value("hr", hr_m), "n": len(manual),
                     "n_bad": _bad_count("hr", manual), "basis": f"最近 {days} 天的手動量測（安靜坐著）",
                     "baseline": None}
    else:
        allhr = recent["hr"].dropna()
        hr_m = allhr.mean()
        out["hr"] = {"num": hr_m, "value": "—" if pd.isna(hr_m) else f"{hr_m:.0f}",
                     "grade": "無資料" if pd.isna(hr_m) else REF, "n": len(allhr), "n_bad": 0,
                     "basis": f"最近 {days} 天全天心跳平均（沒有安靜時的手動量測，所以只供參考、不分級）",
                     "baseline": None}

    # HRV：個人差異很大，所以除了固定標準，也算「個人基準」＝過去 30 天的平均
    rm_s = recent["rmssd"].dropna()
    rm = rm_s.mean()
    base_rm = base["rmssd"].dropna().mean()
    out["rmssd"] = {"num": rm, "value": "—" if pd.isna(rm) else f"{rm:.0f}", "grade": grade_value("rmssd", rm),
                    "n": len(rm_s), "n_bad": _bad_count("rmssd", rm_s), "basis": f"最近 {days} 天",
                    "baseline": None if pd.isna(base_rm) else base_rm}

    med, n_med, n_bad_med, base_med = float("nan"), 0, 0, None
    if not eeg.empty and "Meditation" in eeg:
        last = eeg["date"].max()
        m_s = eeg.loc[eeg["date"] > last - pd.Timedelta(days=days), "Meditation"].dropna()
        med, n_med, n_bad_med = m_s.mean(), len(m_s), _bad_count("meditation", m_s)
        b = eeg.loc[eeg["date"] > last - pd.Timedelta(days=baseline_days), "Meditation"].mean()
        base_med = None if pd.isna(b) else b
    out["meditation"] = {"num": med, "value": "—" if pd.isna(med) else f"{med:.0f}",
                         "grade": grade_value("meditation", med), "n": n_med, "n_bad": n_bad_med,
                         "basis": f"最近 {days} 天的腦波紀錄", "baseline": base_med}
    return out
