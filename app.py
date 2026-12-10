"""
app.py：香當有感 ScentiQ（第四版：訪客 / 一般用戶 / 管理員）

一打開就是「訪客模式」，不用登入就能上傳資料、看分析；
想保存並查看自己過往的紀錄，再註冊帳號（註冊後就是一般用戶）。

執行方式（在終端機裡，先 cd 到這個資料夾）：
    streamlit run app.py

這一版的架構（每個檔案負責一件事）：
    app.py             ← 你現在看的檔案：訪客畫面、登入/註冊、兩種模式的網頁長相
    database.py        ← 示範資料庫：帳號、資料、通知、修改請求
    health_rules.py    ← 健康等級的標準（優/一般/不太樂觀）和建議
    experiment_view.py ← 原本第二版的「精油前後比較」畫面
    loaders.py         ← 讀 CSV / Excel、清理資料

舊版本都還在：app_舊版備份.py（第一版）、app_第二版備份.py（第二版）。
"""

import os

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import database as db
import experiment_view
import health_rules as rules
import loaders
import sleep_view
import viz
import cursor_fx
import chart_notes

st.set_page_config(page_title="香當有感 ScentiQ", page_icon="🌿", layout="wide")

# ---------------------------------------------------------------------------
# 科技賽博風格的外觀：深色底、霓虹青＋洋紅的標題光暈、發光的外框、淡淡的格線背景
# （顏色主設定在 .streamlit/config.toml；這裡用 CSS 加上「光」和「格線」這些裝飾）
# ---------------------------------------------------------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700&family=JetBrains+Mono:wght@400;600&display=swap');
.stApp {
  background:
    radial-gradient(1200px 600px at 85% -10%, rgba(255,79,216,0.10), transparent 60%),
    radial-gradient(900px 500px at -10% 10%, rgba(34,211,238,0.10), transparent 60%),
    linear-gradient(rgba(34,211,238,0.035) 1px, transparent 1px) 0 0 / 40px 40px,
    linear-gradient(90deg, rgba(34,211,238,0.035) 1px, transparent 1px) 0 0 / 40px 40px,
    #0b1020;
}
h1 {
  font-family: 'Orbitron', 'Noto Sans TC', sans-serif !important; letter-spacing: 0.04em;
  background: linear-gradient(90deg, #22d3ee 0%, #a78bfa 50%, #ff4fd8 100%);
  -webkit-background-clip: text; background-clip: text; color: transparent !important;
  filter: drop-shadow(0 0 12px rgba(34,211,238,0.35));
}
h2, h3, h4 { color: #e6f1ff !important; text-shadow: 0 0 10px rgba(34,211,238,0.25); }
h3::before, h4::before { content: "▍"; color: #22d3ee; margin-right: 6px; text-shadow: 0 0 8px #22d3ee; }
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0e1530 0%, #0b1020 100%);
  border-right: 1px solid rgba(34,211,238,0.25); box-shadow: 4px 0 24px rgba(34,211,238,0.08);
}
[data-testid="stVerticalBlockBorderWrapper"] {
  border-color: rgba(34,211,238,0.30) !important; box-shadow: 0 0 18px rgba(34,211,238,0.08) inset;
  border-radius: 10px;
}
[data-testid="stMetricValue"] {
  font-family: 'JetBrains Mono', monospace; color: #22d3ee; text-shadow: 0 0 12px rgba(34,211,238,0.55);
}
.stTabs [data-baseweb="tab"] { font-weight: 600; }
.stTabs [aria-selected="true"] { color: #22d3ee !important; text-shadow: 0 0 8px rgba(34,211,238,0.7); }
.stButton > button, .stFormSubmitButton > button {
  border: 1px solid #22d3ee; box-shadow: 0 0 10px rgba(34,211,238,0.25); transition: box-shadow .2s;
}
.stButton > button:hover, .stFormSubmitButton > button:hover { box-shadow: 0 0 18px rgba(34,211,238,0.6); }
[data-testid="stDataFrame"] { border: 1px solid rgba(34,211,238,0.25); border-radius: 8px; }
code { color: #ff4fd8 !important; }
/* 左側功能選單：把單選按鈕變成一排「選單項目」，選到的那一項發光 */
.nav-title { font-family: 'Orbitron', sans-serif; color: #22d3ee; letter-spacing: .12em; font-size: .8rem;
             margin: 4px 0 8px 4px; text-shadow: 0 0 8px rgba(34,211,238,.6); }
[data-testid="stSidebar"] [data-testid="stRadio"], [data-testid="stSidebar"] [data-testid="stRadio"] > div,
[data-testid="stSidebar"] [role="radiogroup"] { width: 100%; }
[data-testid="stSidebar"] [role="radiogroup"] { gap: 4px; display: flex; flex-direction: column; align-items: stretch; }
[data-testid="stSidebar"] [role="radiogroup"] label {
  width: 100%; box-sizing: border-box; display: flex; padding: 10px 12px; border-radius: 8px; border: 1px solid transparent;
  transition: background .15s, border-color .15s; cursor: pointer; }
[data-testid="stSidebar"] [role="radiogroup"] label > div > div:not([data-testid="stMarkdownContainer"]) { display: none; }  /* 藏起小圓點 */
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: rgba(34,211,238,.06); }
[data-testid="stSidebar"] [role="radiogroup"] label[data-selected="true"] {
  background: rgba(34,211,238,.12); border-color: rgba(34,211,238,.55);
  box-shadow: 0 0 14px rgba(34,211,238,.25); }
[data-testid="stSidebar"] [role="radiogroup"] label[data-selected="true"] p { color: #22d3ee; font-weight: 700; }
[data-testid="stSidebar"] [role="radiogroup"] p { font-size: 1rem; }
.block-container { padding-top: 2.2rem; }   /* 右上角帳號按鈕那一列不要佔太多空間 */
</style>
""", unsafe_allow_html=True)
cursor_fx.enable()   # 滑鼠霓虹粒子特效（程式在 cursor_fx.py）
db.init_db()   # 第一次執行會自動建立示範資料

BLUE, ORANGE = "#338ced", "#e76624"   # 深色科技風的藍、橘（和 viz.py 一致）
METRIC_ORDER = ["meditation", "bp", "hr", "rmssd"]   # 腦波是平台的主角，排第一


# ===========================================================================
# 共用小工具
# ===========================================================================
def side_nav(items, key: str) -> str:
    """
    左側的功能選單（取代原本畫面上方的分頁）。
    items：[(代號, 顯示的文字), ...]；回傳目前選到的代號。
    用「代號」而不是文字來記住選到哪一頁，這樣文字裡的數字（例如通知數）變了也不會跳回第一頁。
    """
    labels = dict(items)
    with st.sidebar:
        st.markdown("<div class='nav-title'>MENU · 功能選單</div>", unsafe_allow_html=True)
        return st.radio("功能選單", list(labels), format_func=labels.get, key=key,
                        label_visibility="collapsed")


def account_menu(title: str):
    """右上角的帳號按鈕：點開才看到帳號資訊、登出、改密碼（原本放在左側欄）。回傳展開的小視窗。"""
    _, right = st.columns([5, 1.4])
    return right.popover(title, width="stretch")


def chart_subtitle(title: str, detail: str) -> str:
    """圖表上方的一行小標：左邊亮青色的重點、右邊灰色的說明，例如「擦前 vs. 擦後｜每天一條線…」。"""
    return (f"<div style='margin:2px 0 6px;font-size:0.95rem'>"
            f"<span style='color:#22d3ee;font-weight:700'>{title}</span>"
            f"<span style='color:#7d8aa8'>｜{detail}</span></div>")


def footer_note(text: str):
    st.divider()
    st.caption(text)


def badge(grade: str) -> str:
    """把等級變成一個有顏色的小標籤（用一點 HTML）。"""
    color = rules.GRADE_COLOR.get(grade, "#b8b7b2")
    return (f"<span style='background:{color};color:white;padding:2px 10px;border-radius:10px;"
            f"font-size:0.9em'>{grade}</span>")


def eeg_from_upload(files, key, where=None):
    """
    把使用者上傳的腦波檔（可以一次好幾個）變成平台用的表格（date、stage、各指標）。
    - .xlsx：別人整理好的「擦前／擦後幾分鐘」Excel，直接讀。
    - .csv：腦波儀原始紀錄（一秒一列），裡面沒寫何時擦精油。預設照實驗流程自動切
      （開始記錄後第 5 分鐘擦油）；也可以改成自己填擦油時間。
    where：要把這些輸入框畫在哪裡（側欄或某個框框），沒給就畫在主畫面。
    """
    where = where or st
    if not isinstance(files, list):
        files = [files]
    files = [f for f in files if f is not None]
    parts = []
    csvs = [f for f in files if loaders.is_eeg_raw_csv(f)]
    for f in files:
        if f not in csvs:
            f.seek(0)
            parts.append(loaders.load_eeg_excel(f))
    if csvs:
        mode = where.radio("怎麼決定擦精油的時間？",
                           ["照實驗流程自動切", "我自己填擦油時間"], key=f"{key}_mode",
                           help="實驗流程：戴上後前 5 分鐘＝擦前；接著擦油 5 分鐘（不算）；擦油後 5～30 分鐘＝擦後。")
        if mode == "照實驗流程自動切":
            where.caption("擦前＝開始記錄的前 5 分鐘；擦油後 0～5 分鐘不算；擦後＝擦油後 5～30 分鐘，每 5 分鐘一段。")
        for f in csvs:
            f.seek(0)
            raw = loaders.load_eeg_raw_csv(f)
            good, r = loaders.clean_eeg_raw(raw)
            name = getattr(f, "name", "腦波檔")
            where.markdown(f"**{name}**")
            where.caption(f"{r['開始']:%m/%d %H:%M:%S}～{r['結束']:%H:%M:%S}，共 {r['總列數']} 秒；"
                          f"訊號不好、已丟掉 {r['丟掉列數']} 秒。")
            if good.empty:
                where.warning("這份紀錄裡沒有任何一秒訊號是好的，沒辦法分析。")
                continue
            if mode == "照實驗流程自動切":
                oil = loaders.protocol_oil_time(raw)
                where.caption(f"推算擦油時間：{oil:%H:%M:%S}")
            else:
                guess = loaders.protocol_oil_time(raw).floor("min")
                c1, c2 = where.columns(2)
                d = c1.date_input("擦油日期", value=guess.date(), key=f"{key}_{name}_d")
                t = c2.time_input("擦油時間", value=guess.time(), step=60, key=f"{key}_{name}_t")
                oil = pd.Timestamp.combine(d, t)
            eeg = loaders.eeg_raw_to_stages(good, oil)
            # 把每秒的原始資料留著（只留在這次開啟的網頁裡），「每秒時間軸」圖要用
            st.session_state.setdefault("eeg_raw", {})[f"{oil:%Y-%m-%d}"] = (good, oil)
            stages = set(eeg["stage"].astype(str)) if not eeg.empty else set()
            if "pre" not in stages:
                where.warning("擦油「之前」沒有足夠的好訊號（至少 30 秒），這份不能比較擦前擦後。")
            elif len(stages) == 1:
                where.warning("擦油「之後」沒有足夠的好訊號，這份不能比較擦前擦後。")
            else:
                where.caption("✅ 已切出：" + "、".join(s for s in loaders.STAGE_ORDER if s in stages))
            parts.append(eeg)
    parts = [p for p in parts if not p.empty]
    if not parts:
        return pd.DataFrame()
    out = pd.concat(parts, ignore_index=True)
    out["stage"] = pd.Categorical(out["stage"].astype(str), categories=loaders.STAGE_ORDER, ordered=True)
    return out.sort_values(["date", "stage"]).reset_index(drop=True)


def load_person(username):
    """讀一個人的資料，並先清理掉量測失敗的筆數。"""
    raw = db.get_watch(username)
    clean, _ = loaders.clean_watch(raw)
    eeg = db.get_eeg(username)
    return raw, clean, eeg


def daily_table(clean: pd.DataFrame, eeg: pd.DataFrame) -> pd.DataFrame:
    """把「很多筆量測」變成「每天一個平均值」，畫趨勢圖比較清楚。"""
    d = clean.assign(日期=clean["time"].dt.normalize()).groupby("日期")[["sys", "dia", "hr", "rmssd", "stress"]].mean()
    if not eeg.empty:
        e = eeg.groupby("date")[["Meditation", "Attention"]].mean().rename(
            columns={"Meditation": "meditation", "Attention": "attention"})
        e.index.name = "日期"
        d = d.join(e, how="outer")
    return d.reset_index()


def trend_chart(daily: pd.DataFrame, metric: str, height=300, key=None):
    """
    畫某個指標每天的變化，背景塗上綠/黃/紅，代表 優/一般/不太樂觀 的範圍。
    這樣使用者不用記數字，看線落在哪個顏色就知道。
    """
    info = rules.METRICS[metric]
    fig = go.Figure()
    if metric == "bp":
        cols = [("sys", "收縮壓", BLUE), ("dia", "舒張壓", ORANGE)]
    else:
        cols = [(metric, info["label"], BLUE)]
    values = []
    for col, name, color in cols:
        if col in daily:
            s = daily[["日期", col]].dropna()
            values += s[col].tolist()
            fig.add_scatter(x=s["日期"], y=s[col], name=name, mode="lines+markers",
                            line=dict(color=color, width=2.5), marker=dict(size=6))
    if not values:
        st.caption("還沒有資料")
        return
    lo, hi = min(values) - 8, max(values) + 8
    if metric == "bp":
        lo, hi = min(lo, 45), max(hi, 140)
    for low, high, grade in ([] if metric == "hr" else info["bands"]):   # 背景色塊（心跳全天平均不塗，見上面說明）
        if high > lo and low < hi:
            fig.add_hrect(y0=max(low, lo), y1=min(high, hi), fillcolor=rules.GRADE_COLOR[grade],
                          opacity=0.12, line_width=0)
    if metric == "bp":
        fig.add_hline(y=80, line_dash="dot", line_color=ORANGE,
                      annotation_text="舒張壓標準 80", annotation_position="bottom right")
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=30, b=10), plot_bgcolor="rgba(0,0,0,0)",
                      yaxis=dict(range=[lo, hi], title=info["unit"], gridcolor="rgba(34,211,238,0.10)"),
                      hovermode="x unified", legend=dict(orientation="h", y=1.12, x=0))
    st.plotly_chart(fig, width="stretch", key=key)   # key：同一頁有多張一樣的圖時，用來區分


def grade_cards(summary: dict, metrics=None):
    """健康等級卡片：數字 + 等級 + 標準。metrics：要顯示哪幾張（沒給就全部）。"""
    metrics = metrics or METRIC_ORDER
    cols = st.columns(4)
    for col, m in zip(cols, metrics):
        info, s = rules.METRICS[m], summary[m]
        with col.container(border=True):
            st.markdown(f"**{info['label']}**")
            st.markdown(f"<span style='font-size:2em;font-weight:600'>{s['value']}</span> "
                        f"<span style='color:#777'>{info['unit']}</span>", unsafe_allow_html=True)
            st.markdown(f"{rules.GRADE_EMOJI[s['grade']]} 目前狀況：{badge(s['grade'])}", unsafe_allow_html=True)
            # 不只給平均：也說「用了幾筆、其中幾筆偏高/偏低」，避免平均把偶爾的異常蓋掉
            if s.get("n"):
                extra = f"，其中 **{s['n_bad']}** 筆落在不太樂觀範圍" if s["grade"] != rules.REF else ""
                st.caption(f"依據：{s['basis']}，共 {s['n']} 筆{extra}。")
            # 個人基準：跟「自己過去 30 天」比，比跟所有人的固定標準比更有意義
            if s.get("baseline") and not pd.isna(s["num"]):
                pct = (s["num"] - s["baseline"]) / s["baseline"] * 100
                st.caption(f"📍 你的個人基準（過去 30 天平均）：{s['baseline']:.0f}，最近 7 天 {pct:+.0f}%")
            st.caption(info["rule"])


def explain_and_advise(summary: dict, metrics=None):
    """每個指標：這個數字代表什麼、現在怎樣、建議怎麼做。"""
    for m in (metrics or METRIC_ORDER):
        info, s = rules.METRICS[m], summary[m]
        g = s["grade"]
        title = f"{rules.GRADE_EMOJI[g]} {info['label']}：{s['value']} {info['unit']} → {g}"
        with st.expander(title, expanded=(g == rules.BAD)):
            st.markdown(f"**這是什麼？** {info['explain']}")
            if g in rules.ADVICE[m]:
                st.markdown("**可以怎麼做：**")
                for tip in rules.ADVICE[m][g]:
                    st.markdown(f"- {tip}")
            st.caption(f"判斷標準：{info['rule']}　｜　來源：{info['source']}")


# ===========================================================================
# 共用：三個「看數據」的畫面
# 訪客和一般用戶看到的內容一樣，差別只在「資料從哪裡來」：
#   訪客 → 剛剛上傳的檔案（或範例資料），不會保存
#   一般用戶 → 資料庫裡自己累積的所有紀錄
# 所以把畫面寫成函式，丟資料進去就能畫，兩邊共用，不用寫兩次。
# ===========================================================================
def period_caption(clean: pd.DataFrame, eeg: pd.DataFrame):
    """說明資料涵蓋哪幾天。手錶、腦波只要有其中一種就能顯示，沒有的那種就寫「還沒有」。"""
    parts = []
    if not clean.empty:
        parts.append(f"手錶 {clean['time'].min():%Y-%m-%d} ～ {clean['time'].max():%Y-%m-%d}")
    else:
        parts.append("手錶：還沒有資料")
    if eeg is not None and not eeg.empty:
        parts.append(f"腦波 {eeg['date'].min():%Y-%m-%d} ～ {eeg['date'].max():%Y-%m-%d}（{eeg['date'].nunique()} 天）")
    else:
        parts.append("腦波：還沒有資料")
    st.caption("資料期間：" + "｜".join(parts) + "。等級依「最近 7 天平均」判斷。")


def overview_view(clean: pd.DataFrame, eeg: pd.DataFrame):
    """健康總覽：四張等級卡片 + 每個指標的白話說明與建議。"""
    if clean.empty and (eeg is None or eeg.empty):
        st.warning("還沒有任何資料。請上傳手錶檔案或腦波檔案（登入的用戶點左邊選單的「🔄 裝置同步」上傳）。")
        return
    summary = rules.summarize_user(clean, eeg)
    period_caption(clean, eeg)
    shown = [m for m in METRIC_ORDER if m == "meditation" or not clean.empty]   # 沒有手錶資料就只顯示腦波
    grade_cards(summary, shown)
    if clean.empty:
        st.caption("⌚ 手錶資料是選填的輔助資料；有上傳的話，這裡會多出血壓、心跳、RMSSD 三張卡片。")
    st.markdown(rules.DISCLAIMER)
    st.subheader("每個數字代表什麼？我該怎麼做？")
    explain_and_advise(summary, shown)


def trend_view(clean: pd.DataFrame, eeg: pd.DataFrame):
    """數據趨勢：每個指標每天的變化。"""
    daily = daily_table(clean, eeg)
    st.caption("每個點 = 一天的平均。背景顏色：🟢 優、🟡 一般、🔴 不太樂觀。線落在哪個顏色，就是那天的狀況。")
    c1, c2 = st.columns(2)
    for i, m in enumerate([m for m in METRIC_ORDER if m == "meditation" or not clean.empty]):
        with (c1 if i % 2 == 0 else c2):
            if m == "hr":
                st.markdown("**心跳（每天平均，包含活動時）**")
                st.caption("全天平均會包含走路、運動時的心跳，所以這張圖不塗等級顏色；等級只用安靜時的手動量測判斷。")
            else:
                st.markdown(f"**{rules.METRICS[m]['label']}**")
            trend_chart(daily, m)
    with st.expander("其他指標：壓力指數（deStressIndex）、腦波專注度（Attention）"):
        st.caption("這兩個指標沒有公開的通用標準，所以只看趨勢、不分等級。")
        fig = go.Figure()
        for col, name, color in [("stress", "壓力指數（ASUS 原廠）", BLUE), ("attention", "腦波專注度", ORANGE)]:
            if col in daily:
                s = daily[["日期", col]].dropna()
                fig.add_scatter(x=s["日期"], y=s[col], name=name, mode="lines+markers", line=dict(color=color))
        fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, width="stretch")


def experiment_form(key: str):
    """
    「記錄一次精油實驗」的表單。回傳使用者填的內容（dict），沒按送出就回傳 None。
    為什麼要親手記錄？平台不知道你「什麼時候」擦了精油。以前只能猜「每群量測的第 1 筆是擦前」，
    猜錯結果就不準。有了你填的時間，平台就能準確分出擦前、擦後。
    """
    with st.form(key, clear_on_submit=True):
        st.markdown("**📝 記錄一次精油實驗**")
        c1, c2 = st.columns(2)
        d = c1.date_input("擦精油的日期")
        t = c2.time_input("擦精油的時間", step=60)
        oil = c1.text_input("精油種類（例如：薰衣草）")
        amount = c2.text_input("用量（例如：2 滴）")
        method = c1.selectbox("使用方式", ["塗抹", "擴香", "嗅吸", "其他"])
        notes = c2.text_input("干擾因素（例如：剛喝咖啡、剛運動、睡不好）")
        b1, b2 = st.columns(2)
        before_min = b1.number_input("擦前幾分鐘內的量測算「擦前」", 5, 180, 30, step=5)
        after_min = b2.number_input("擦後幾分鐘內的量測算「擦後」", 5, 240, 60, step=5)
        if st.form_submit_button("儲存這次實驗", type="primary"):
            return {"oil_time": pd.Timestamp.combine(d, t), "oil": oil.strip() or "未填", "amount": amount.strip(),
                    "method": method, "notes": notes.strip(), "before_min": int(before_min),
                    "after_min": int(after_min)}
    return None


def oil_view(raw: pd.DataFrame, clean: pd.DataFrame, eeg: pd.DataFrame, experiments: pd.DataFrame):
    """
    精油使用前後的比較。
    有記錄實驗 → 用記錄的擦精油時間分擦前／擦後；沒有 → 退回「依量測順序推測」，並清楚標示。
    """
    if len(experiments):
        sessions = loaders.sessions_from_experiments(clean, experiments)
        st.caption(f"依你記錄的 {len(experiments)} 次精油實驗分組（擦精油前後指定時間內的量測）。")
        experiment_view.summary_cards(sessions, eeg, inferred=False)
    else:
        sessions = loaders.find_sessions(raw, clean)
        experiment_view.summary_cards(sessions, eeg, inferred=True)


EEG_MEANING = {
    "Attention": "專注度（0～100，腦波儀自己算的分數）",
    "Meditation": "放鬆度（0～100，越高越放鬆）",
    "Pressure": "壓力（= 100 − 放鬆度，不是另外量的）",
    "Delta": "δ 波：很深的睡眠時最多",
    "Theta": "θ 波：想睡、淺眠、放空時變多",
    "Low Alpha": "低 α 波：閉眼放鬆、安靜時變多",
    "High Alpha": "高 α 波：放鬆但清醒",
    "Low Beta": "低 β 波：平常清醒、做事時",
    "High Beta": "高 β 波：緊張、焦慮、很用力思考時變多",
    "Low Gamma": "低 γ 波：高度專注、處理很多資訊時",
    "High Gamma": "高 γ 波：同上；也很容易混進肌肉雜訊（咬牙、眨眼）",
}


def eeg_detail_view(eeg: pd.DataFrame):
    """腦波每一個指標（包含 Delta～High Gamma 各頻段）在擦前、擦後各時段的值。"""
    st.markdown("#### 🔬 所有腦波指標（含 Delta～High Gamma 各頻段）")
    if eeg is None or eeg.empty:
        st.write("還沒有腦波資料。")
        return
    metrics = [c for c in loaders.EEG_METRICS if c in eeg.columns]
    days = eeg["date"].nunique()
    st.caption(f"共 {days} 天的腦波資料。每格是該時段的值" + ("（多天時取各天平均）。" if days > 1 else "。")
               + "頻段的數字沒有單位、每個人差很多，所以重點看**同一個人擦前、擦後的變化**，不要跟別人比大小。")
    avg = eeg.groupby("stage", observed=True)[metrics].mean()      # 列 = 時段，欄 = 指標
    table = avg.T                                                   # 轉過來：列 = 指標，欄 = 時段
    table.columns = [str(c) for c in table.columns]
    if "pre" in table.columns and len(table.columns) > 1:
        after = table.drop(columns="pre").mean(axis=1)
        table["擦後平均比擦前"] = ((after - table["pre"]) / table["pre"] * 100).map(
            lambda v: "" if pd.isna(v) else f"{v:+.0f}%")
    table.insert(0, "意思", [EEG_MEANING.get(m, "") for m in table.index])
    table = table.rename(columns={"pre": "擦前"})
    st.dataframe(table, width="stretch", height=(len(table) + 1) * 35 + 3,   # 高度剛好放得下每一列，不用捲
                 column_config={c: st.column_config.NumberColumn(format="%.0f")
                                for c in table.columns if c not in ("意思", "擦後平均比擦前")})



def stage_label(stage) -> str:
    """把程式裡的時段名稱翻成畫面上看得懂的字：pre → 擦前，5 min → 擦後 5～10 分。"""
    s = str(stage)
    if s == "pre":
        return "擦前"
    k = int(s.split()[0])
    return f"擦後 {k}～{k + 5} 分"


def eeg_view(eeg: pd.DataFrame):
    """
    🧠 腦波分析：平台的主畫面。
    1. 一句話結論（放鬆度、專注度：擦前 → 擦後）
    2. 每一天的擦前、擦後
    3. 折線圖：一個指標在每個時段怎麼變
    4. 所有指標（含 Delta～High Gamma）的完整表格
    """
    st.markdown("### 🧠 腦波分析：擦精油前 vs 擦精油後")
    if eeg is None or eeg.empty:
        st.info("還沒有腦波資料。請在左邊（登入後在「🔄 裝置同步」）上傳腦波儀匯出的 CSV，可以一次選好幾天。")
        return
    wide = {m: eeg.pivot_table(index="date", columns="stage", values=m, observed=True)
            for m in ("Meditation", "Attention") if m in eeg}
    days = eeg["date"].nunique()
    st.caption(f"共 **{days} 天**。每天 = 一次實驗：戴上後前 5 分鐘是「擦前」，擦油後 5～30 分鐘是「擦後」。"
               "「擦後」的值 = 擦後各時段的平均。")

    # ---- 1. 一句話結論 ----
    cols = st.columns(3)
    results = {}
    for col, (m, name, good_up) in zip(cols, [("Meditation", "放鬆度 Meditation", True),
                                              ("Attention", "專注度 Attention", None)]):
        w = wide.get(m)
        if w is None or "pre" not in w or w.shape[1] < 2:
            col.metric(name, "—")
            continue
        r = experiment_view.paired_compare(w["pre"], w.drop(columns="pre").mean(axis=1))
        results[m] = r
        col.metric(f"{name}（擦後）", f"{r['後 平均']:.1f} 分", f"{r['平均變化(後-前)']:+.1f} 分（擦前 {r['前 平均']:.1f}）",
                   delta_color="normal" if good_up else "off")
    cols[2].metric("實驗天數", f"{days} 天", help="天數越多，結果越可靠。少於 10 天時結果很不穩定。")
    if "Meditation" in results:
        r = results["Meditation"]
        down = sum((wide["Meditation"].drop(columns="pre").mean(axis=1) < wide["Meditation"]["pre"]).fillna(False))
        st.markdown(f"**放鬆度**：{r['組數 n']} 天裡有 **{r['組數 n'] - down} 天上升、{down} 天下降**。"
                    + experiment_view.explain_p(r["t 檢定 p 值"], r["組數 n"])
                    + (f"（p = {r['t 檢定 p 值']:.3f}）" if r["t 檢定 p 值"] is not None else "") + "。")
        if r["組數 n"] < experiment_view.SMALL_N:
            st.caption(f"⚠️ 只有 {r['組數 n']} 天，結果很不穩定，只能當參考。")

    # ---- 2. 每一天 ----
    st.markdown("#### 📅 每一天的擦前 → 擦後")
    rows = []
    for d in sorted(eeg["date"].unique()):
        row = {"日期": pd.Timestamp(d).strftime("%Y-%m-%d")}
        for m, name in [("Meditation", "放鬆度"), ("Attention", "專注度")]:
            w = wide.get(m)
            if w is None or d not in w.index:
                continue
            pre = w.loc[d].get("pre")
            post = w.loc[d].drop(labels="pre", errors="ignore").mean()
            row[f"{name} 擦前"], row[f"{name} 擦後"] = pre, post
            row[f"{name} 變化"] = "" if pd.isna(pre) or pd.isna(post) else f"{post - pre:+.1f}"
        rows.append(row)
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="%.1f")
                                for c in pd.DataFrame(rows).columns if c.endswith(("擦前", "擦後"))})

    # ---- 2b + 3. 左右並排：左 = 擦前 vs 擦後（連線圖）、右 = 每個時段的變化（折線圖） ----
    st.markdown("#### 🔀 擦前到擦後，怎麼變？")
    left, right = st.columns(2, gap="large")
    metrics = [c for c in loaders.EEG_METRICS if c in eeg.columns]
    with left:
        st.markdown(chart_subtitle("擦前 vs. 擦後", "每天一條線，虛線為所有天平均"), unsafe_allow_html=True)
        pm = st.radio("指標", [m for m in ("Meditation", "Attention") if m in eeg], horizontal=True,
                      key="eeg_pp_metric",
                      format_func=lambda x: {"Meditation": "放鬆度 Meditation", "Attention": "專注度 Attention"}[x])
        fig_pp = viz.eeg_pre_post(eeg, pm)
        if fig_pp is not None:
            st.plotly_chart(fig_pp, width="stretch")
            chart_notes.pre_post_note(eeg, pm)
    with right:
        st.markdown(chart_subtitle("擦後 5～30 分鐘", "每 5 分鐘一段，看變化何時出現"), unsafe_allow_html=True)
        m = st.selectbox("要看哪個指標", metrics, index=metrics.index("Meditation") if "Meditation" in metrics else 0,
                         format_func=lambda x: f"{x}　{EEG_MEANING.get(x, '')}", key="eeg_view_metric")
        fig = go.Figure()
        for d, g in eeg.groupby("date"):
            g = g.sort_values("stage")
            fig.add_scatter(x=[stage_label(x) for x in g["stage"]], y=g[m], mode="lines+markers",
                            name=pd.Timestamp(d).strftime("%m/%d"), line=dict(width=1.5), opacity=0.6)
        avg = eeg.groupby("stage", observed=True)[m].mean()
        fig.add_scatter(x=[stage_label(x) for x in avg.index], y=avg.values, mode="lines+markers",
                        name="平均", line=dict(color=viz.INK, width=4, dash="dash"))
        fig.update_layout(height=380, margin=dict(l=10, r=10, t=30, b=10), plot_bgcolor="rgba(0,0,0,0)",
                          yaxis_title=m, xaxis_title="時段", hovermode="x unified",
                          legend=dict(orientation="h", y=1.1, x=0))
        st.plotly_chart(fig, width="stretch")
        chart_notes.stage_line_note(eeg, m, stage_label)

    # ---- 3b. 每秒時間軸（只有剛上傳原始 CSV 時才有每秒資料） ----
    raws = st.session_state.get("eeg_raw", {})
    days_with_raw = [d for d in sorted(raws) if d in set(eeg["date"].dt.strftime("%Y-%m-%d"))]
    st.markdown("#### ⏱️ 每秒時間軸")
    if days_with_raw:
        c1, c2 = st.columns(2)
        day = c1.selectbox("哪一天", days_with_raw, key="eeg_tl_day")
        tm = c2.selectbox("指標", metrics, index=metrics.index("Meditation") if "Meditation" in metrics else 0,
                          key="eeg_tl_metric", format_func=lambda x: f"{x}　{EEG_MEANING.get(x, '')}")
        good, oil = raws[day]
        st.plotly_chart(viz.eeg_timeline(good, oil, tm), width="stretch")
        st.caption("淺藍細線 = 每一秒的值（跳很大是正常的）；深藍粗線 = 每 30 秒取中位數，比較看得出趨勢。"
                   "背景：灰色 = 擦前、橘色 = 正在擦油（不算）、藍色 = 擦後。")
        st.markdown("#### ▶️ 腦波重播：把這一天從頭播一遍")
        fig_rp = viz.eeg_replay(good, oil)
        if fig_rp is not None:
            st.plotly_chart(fig_rp, width="stretch")
            chart_notes.box(
                ["按左下角 **▶ 播放**，放鬆度（藍）和專注度（橘）的線會跟著時間一點一點畫出來；"
                 "隨時可以按 **⏸ 暫停**，或拖下面的拉桿跳到任何時間點。",
                 "橫軸 **0 = 開始擦精油的那一刻**：負的是擦油前，0～5 分鐘正在擦油（不算），5～30 分鐘是擦後。",
                 "上方標題會即時顯示現在是第幾分幾秒、在哪一段、兩個分數是多少。",
                 "畫的是每 30 秒的中位數（把每秒亂跳的雜訊磨平），每 10 秒前進一格。"],
                ["播放時特別注意**擦油那段（橘色背景）**前後：如果一擦完分數就掉、之後慢慢回升，"
                 "可能是擦油時的動作干擾，而不是精油本身的效果。"])
    else:
        st.caption("這張圖需要「每秒」的原始資料：在左邊（或「🔄 裝置同步」）上傳腦波儀 CSV 後就會出現。"
                   "存進帳號的只有切好的時段平均，所以登入後只看舊紀錄時不會有這張圖。")

    # ---- 3c. 頻段組成 ----
    fig_bc = viz.band_composition(eeg)
    if fig_bc is not None:
        st.markdown("#### 🎨 腦波組成：每個時段，各種腦波占多少")
        st.plotly_chart(fig_bc, width="stretch")
        chart_notes.composition_note(eeg)
    fig_br = viz.band_race(eeg)
    if fig_br is not None:
        st.markdown("#### 🎞 腦波組成動畫：擦前 → 擦後一段一段播")
        st.plotly_chart(fig_br, width="stretch")
        chart_notes.box(
            ["按 **▶ 播放**，畫面會從「擦前」開始，每 5 分鐘一段依序換過去，長條會變長或變短。",
             "長條 = 那種腦波占全部腦波的 %；括號裡是**比擦前多或少幾個百分點**。",
             "看哪一條在擦後一直變長：α（放鬆）、θ（想睡）變長，通常代表比較放鬆；β（緊張）變長則相反。"],
            [])

    # ---- 3d. 變化熱圖 ----
    fig_hm = viz.change_heatmap(eeg, metrics)
    if fig_hm is not None:
        st.markdown("#### 🌡️ 一張圖看全部指標：比擦前變多少 %")
        st.plotly_chart(fig_hm, width="stretch")
        chart_notes.heatmap_note(eeg, metrics, stage_label)

    # ---- 4. 所有指標 ----
    eeg_detail_view(eeg)
    st.markdown(experiment_view.LIMITATIONS)


def experiments_table(experiments: pd.DataFrame):
    if len(experiments):
        show = experiments.rename(columns={"oil_time": "擦精油時間", "oil": "精油", "amount": "用量", "method": "方式",
                                           "notes": "干擾因素", "before_min": "擦前(分)", "after_min": "擦後(分)"})
        st.dataframe(show[["擦精油時間", "精油", "用量", "方式", "干擾因素", "擦前(分)", "擦後(分)"]],
                     hide_index=True, width="stretch")
    else:
        st.caption("還沒有任何實驗紀錄。")


def simulated_note(raw: pd.DataFrame, username=None):
    """資料裡有模擬資料時，明白告訴使用者，避免誤以為是真的裝置量測。"""
    if username is not None and db.is_demo_user(username):
        st.warning("🧪 **這是虛構的示範帳號**：這個人不存在，裡面的**手錶和腦波數據全部是程式模擬的**"
                   "（用範例資料加上亂數變出來），只是用來展示平台功能，不是任何人的真實紀錄。")
        return
    if "source" in raw and len(raw):
        n = int(raw["source"].apply(db.is_simulated).sum())
        if n:
            st.warning(f"🧪 這裡有 **{n} 筆是模擬資料**（示範用，不是手錶真的量到的），"
                       "請不要當成真實健康紀錄解讀。來源可以在「📋 我的原始資料」查看。")


def person_dashboard(username):
    """一個人的健康總覽（一般用戶看自己、管理員看某位員工，都用這個）。"""
    raw, clean, eeg = load_person(username)
    if clean.empty and eeg.empty:
        st.warning("還沒有任何資料。")
        return None
    simulated_note(raw, username)
    summary = rules.summarize_user(clean, eeg)
    period_caption(clean, eeg)
    grade_cards(summary)
    st.markdown(rules.DISCLAIMER)
    return raw, clean, eeg, summary


# ===========================================================================
# 訪客模式（一打開平台就是這個畫面，不用登入）
# ===========================================================================
users = db.get_users()
# 虛構的示範員工，名字後面加「🧪示範」，在任何名單裡都一眼看得出來不是真人
name_of = {u: n + ("（🧪示範）" if db.is_demo_user(u) else "") for u, n in zip(users["username"], users["name"])}
dept_of = dict(zip(users["username"], users["dept"]))

# 開發者截圖用的捷徑：網址加 ?user=admin 就直接登入。
# ⚠️ 這等於「不用驗證就能冒充任何人」，是資安漏洞，所以預設「關閉」。
# 只有開發者自己在終端機先設定環境變數 SCENTIQ_DEV_SHORTCUT=1 才會打開。正式版要整段刪掉。
DEV_SHORTCUT = os.environ.get("SCENTIQ_DEV_SHORTCUT") == "1" and not db.PRODUCTION   # 正式模式下一定關閉
if DEV_SHORTCUT and "user" not in st.session_state and st.query_params.get("user") in name_of:
    st.session_state.user = st.query_params.get("user")


def has_guest_data(watch_file, eeg_file) -> bool:
    has_sleep = len(st.session_state.get("guest_sleep", [])) > 0
    return bool(watch_file or eeg_file or has_sleep)


def save_guest_data(u, watch_file, eeg_file):
    """
    把訪客模式剛剛上傳／填寫的資料存進帳號 u（註冊或登入時都會用到）。
    已經存過的日期不會被覆蓋（規則寫在 database.py）。存完把訪客的暫存清掉，避免重複存。
    """
    notes = []
    if watch_file:
        watch_file.seek(0)          # 檔案剛剛被讀過一次，要「倒帶」回開頭才能再讀
        notes.append(db.import_watch_file(u, watch_file))
    if eeg_file:
        # 原始 CSV 要用畫面上填的擦油時間切好段，所以存「已經切好的表格」
        notes.append(db.import_eeg_df(u, st.session_state.get("guest_eeg_df")))
    gs = st.session_state.get("guest_sleep")
    if gs is not None and len(gs):
        recs = gs.to_dict("records")
        saved = sum(1 for rec in recs if db.add_sleep(u, **rec))
        skipped = len(recs) - saved
        notes.append(f"已保存 {saved} 晚睡眠資料。" + (f"另有 {skipped} 晚帳號裡已經有了，沒有覆蓋。" if skipped else ""))
        st.session_state.guest_sleep = gs.iloc[0:0]
    st.session_state["login_notes"] = notes     # 登入後在畫面上方顯示「存了什麼」


def login_form(watch_file=None, eeg_file=None):
    # st.form：把輸入框包成一組，按下按鈕時才一起送出
    with st.form("login"):
        u = st.text_input("帳號")
        pw = st.text_input("密碼", type="password")   # type="password"：打字時顯示成 ●●●
        keep = False
        if has_guest_data(watch_file, eeg_file):
            # 訪客時填的睡眠、上傳的檔案，登入時可以一起存進帳號，不用重做一次
            keep = st.checkbox("把我剛剛在訪客模式上傳／填寫的資料（腦波、手錶、睡眠）存進帳號", value=True)
        if st.form_submit_button("登入", type="primary", width="stretch"):
            ok, msg = db.login(u.strip(), pw)   # 連錯 5 次會鎖 15 分鐘（見 database.py 的 login）
            if ok:
                if keep:
                    save_guest_data(u.strip(), watch_file, eeg_file)
                st.session_state.user = u.strip()
                st.rerun()
            else:
                st.error(msg)


def register_form(watch_file, eeg_file):
    st.caption("註冊後就是**一般用戶**，你的數據會被保存下來，之後登入就能看到自己過往的所有紀錄。"
               "管理員帳號由公司指定，不能自己註冊（避免任何人都能看到全公司的健康資料）。")
    with st.form("register"):
        r_user = st.text_input("帳號（英文字母、數字、底線，3–20 字）")
        r_name = st.text_input("姓名")
        r_dept = st.text_input("部門")
        r_pw = st.text_input("密碼（至少 8 字）", type="password")
        r_pw2 = st.text_input("再輸入一次密碼", type="password")
        keep = False
        if has_guest_data(watch_file, eeg_file):
            # 訪客剛剛上傳過檔案：讓他選要不要把這些資料直接存進新帳號，當作第一筆紀錄
            keep = st.checkbox("把我剛剛上傳的資料一起存進新帳號", value=True)
        if st.form_submit_button("註冊並登入", type="primary", width="stretch"):
            ok, msg = db.register_user(r_user, r_name, r_dept, r_pw, r_pw2)
            if not ok:
                st.error(msg)
                return
            u = r_user.strip()
            if keep:
                save_guest_data(u, watch_file, eeg_file)
            st.session_state.user = u       # 註冊成功就直接登入，不用再打一次帳密
            st.rerun()


def guest_mode():
    page = side_nav([("eeg", "🧠 腦波分析"), ("sleep", "😴 睡眠"), ("overview", "🏠 健康總覽"),
                     ("trend", "📈 數據趨勢"), ("watch", "⌚ 手錶：精油前後"), ("login", "🔑 登入 / 註冊")],
                    key="nav_guest")
    with account_menu("⚪ 訪客模式"):
        st.markdown("模式：⚪ **訪客**")
        st.caption("訪客可以直接使用，但資料**不會被保存**，關掉網頁就沒了。")
        st.caption("想保存資料：左邊選單點「🔑 登入 / 註冊」。")
    with st.sidebar:
        st.divider()
        st.markdown("#### 上傳你的資料")
        eeg_file = st.file_uploader("① 🧠 腦波（主要）：腦波儀原始紀錄 .csv（可一次選好幾天），或整理好的 Excel .xlsx",
                                    type=["xlsx", "csv"], key="guest_eeg",
                                    accept_multiple_files=True)
        watch_file = st.file_uploader("② ⌚ 手錶（選填、輔助）：ASUS VivoWatch CSV，或 Apple 健康 XML / ZIP",
                                      type=["csv", "xml", "zip"], key="guest_watch")
        # 腦波檔一上傳就在這裡處理：原始 CSV 會在上傳框下面問「何時擦精油」
        eeg = pd.DataFrame()
        try:
            if eeg_file:
                eeg = eeg_from_upload(eeg_file, "guest")
            elif not watch_file:            # 兩個都沒上傳，才用範例資料示範
                eeg = loaders.load_eeg_excel(db.SAMPLE_EEG)
        except Exception as e:
            st.error(f"腦電波檔案讀不懂：{e}")
        st.session_state.guest_eeg_df = eeg     # 註冊時如果要保存，就存這份
        st.caption("兩個都沒上傳時，才用**範例資料**示範；只要上傳任何一個檔案，畫面就只顯示你自己的資料，不會混進範例。")

    st.title("🌿 香當有感 ScentiQ")
    st.subheader("以腦波為主的精油放鬆效果分析平台")
    st.caption("主要資料：BrainLink 腦波儀（Meditation 放鬆度、Attention 專注度、Delta～Gamma 頻段）。"
               "輔助資料（選填）：ASUS VivoWatch 手錶（血壓、心跳、RMSSD）。")
    st.info("👋 你現在是**訪客模式**：不用登入就能看分析結果，但資料不會保存。"
            "想保存並查看自己**過往的紀錄**，請點左邊選單的「🔑 登入 / 註冊」註冊帳號。")

    # 讀資料：
    #   兩個都沒上傳 → 用範例資料示範（並且大大標示）
    #   有上傳任何一個 → 只用使用者自己的檔案，沒上傳的那種就留空，絕不拿範例來補（避免誤會）
    using_sample = not watch_file and not eeg_file
    empty_watch = loaders.load_watch_csv(db.SAMPLE_WATCH).iloc[0:0]   # 欄位一樣、但一筆資料都沒有
    raw = empty_watch
    if watch_file:
        try:
            raw = loaders.load_watch_file(watch_file)
        except Exception as e:
            st.error(f"手錶檔案讀不懂，請確認是 ASUS 匯出的血壓 CSV，或 Apple 健康匯出的 XML / ZIP。（{e}）")
    elif using_sample:
        raw = loaders.load_watch_csv(db.SAMPLE_WATCH)
    if using_sample:
        st.warning("🧪 目前顯示的是**範例資料**（不是你的），只是讓你先看看平台長什麼樣子。"
                   "在左邊上傳你自己的檔案，就會換成你的資料。")
    elif not watch_file:
        pass    # 只有腦波也完全可以用，不用特別提醒
    elif not eeg_file:
        st.caption("你還沒有上傳腦波檔案，所以腦波相關的地方會顯示「還沒有資料」。")
    clean, _ = loaders.clean_watch(raw)

    if page == "eeg":
        eeg_view(eeg)
    elif page == "sleep":
        # 訪客的睡眠紀錄只存在這次開啟的網頁裡，註冊時可以一起存進帳號
        if "guest_sleep" not in st.session_state:
            st.session_state.guest_sleep = pd.DataFrame(columns=["date"] + db.SLEEP_FIELDS)

        def guest_save(rec):
            old = st.session_state.guest_sleep
            if (pd.to_datetime(old["date"]) == pd.Timestamp(rec["date"])).any():
                return False                                               # 同一天已經有了：不覆蓋
            st.session_state.guest_sleep = pd.concat([old, pd.DataFrame([rec])], ignore_index=True)
            return True

        def guest_delete(day):
            old = st.session_state.guest_sleep
            st.session_state.guest_sleep = old[pd.to_datetime(old["date"]).dt.strftime("%Y-%m-%d") != day]

        gs = st.session_state.guest_sleep.copy()
        gs["date"] = pd.to_datetime(gs["date"])
        sleep_view.render(gs, guest_save, guest_delete, key="guest_sleep")
    elif page == "overview":
        overview_view(clean, eeg)
    elif page == "trend":
        trend_view(clean, eeg)
    elif page == "watch":
        # 訪客的實驗紀錄只存在這次開啟的網頁裡（st.session_state），關掉就沒了
        if "guest_exps" not in st.session_state:
            st.session_state.guest_exps = pd.DataFrame(
                columns=["oil_time", "oil", "amount", "method", "notes", "before_min", "after_min"])
        new = experiment_form("exp_guest")
        if new:
            st.session_state.guest_exps = pd.concat([st.session_state.guest_exps, pd.DataFrame([new])],
                                                    ignore_index=True)
            st.rerun()
        exps = st.session_state.guest_exps
        with st.expander(f"這次記錄的精油實驗（{len(exps)} 次，訪客不會保存）"):
            experiments_table(exps)
        oil_view(raw, clean, eeg, exps)
    elif page == "login":
        c1, c2 = st.columns(2)
        with c1.container(border=True):
            st.markdown("#### 📝 註冊新帳號")
            register_form(watch_file, eeg_file)
        with c2.container(border=True):
            st.markdown("#### 🔑 已經有帳號？登入")
            login_form(watch_file, eeg_file)
        if not db.PRODUCTION:   # 正式模式不顯示展示帳號
            with st.expander("🧪 展示用帳號（所有人都是虛擬人物）"):
                st.markdown(f"密碼都是 `{db.DEMO_PASSWORD}`。⚠️ 正式上線時要開「正式模式」，這些帳號就不能用預設密碼登入。")
                # 只列出示範帳號；使用者自己註冊的帳號不能被列出來（那是別人的個資）
                demo_ids = [db.ADMIN[0]] + [e[0] for e in db.EMPLOYEES]
                demo = users[users["username"].isin(demo_ids)][["username", "name", "dept", "role"]].replace(
                    {"role": {"admin": "管理員", "user": "一般用戶"}})
                st.dataframe(demo.rename(columns={"username": "帳號", "name": "姓名", "dept": "部門", "role": "模式"}),
                             hide_index=True, width="stretch")
    footer_note("示範版：不連接真實裝置。等級僅供參考，非醫療診斷。")


if "user" not in st.session_state:
    guest_mode()
    st.stop()      # 訪客畫面到這裡就結束，下面是登入後才會跑的程式

me = st.session_state.user
me_info = db.get_user(me)
is_admin = me_info["role"] == "admin"
notes = db.get_notifications(me)
unread = int((notes["is_read"] == 0).sum())

# ---------------------------------------------------------------------------
# 右上角帳號按鈕：目前是誰、登出、改密碼（左側欄現在專門放功能選單）
# ---------------------------------------------------------------------------
with account_menu(("🟣 " if is_admin else "🔵 ") + f"{me_info['name']}" + (f"　🔔{unread}" if unread else "")):
    st.markdown(f"**{me_info['name']}**　{me_info['dept']}")
    st.markdown("模式：" + ("🟣 **管理員**" if is_admin else "🔵 **一般用戶**"))
    st.markdown(f"🔔 未讀通知：**{unread}**")
    if st.button("登出（回到訪客模式）", width="stretch"):
        del st.session_state["user"]
        st.query_params.clear()
        st.rerun()
    with st.expander("🔑 變更密碼"):
        with st.form("chpw", clear_on_submit=True):
            old = st.text_input("目前的密碼", type="password")
            n1 = st.text_input("新密碼（至少 8 字）", type="password")
            n2 = st.text_input("再輸入一次新密碼", type="password")
            if st.form_submit_button("更新密碼"):
                ok, msg = db.change_password(me, old, n1, n2)
                (st.success if ok else st.error)(msg)
FOOTER = "示範版：尚未和裝置即時串接，資料要自己上傳。示範帳號（emp01–emp08）是虛擬人物。等級僅供參考，非醫療診斷。"


# ===========================================================================
# 共用：通知列表、裝置同步
# ===========================================================================
def show_notifications(username):
    st.subheader("📬 通知")
    n = db.get_notifications(username)
    if n.empty:
        st.write("目前沒有通知。")
        return
    if (n["is_read"] == 0).any() and st.button("全部標為已讀", key=f"read_{username}"):
        db.mark_read(username)
        st.rerun()
    icons = {"警示": "🚨", "修改請求": "✋", "資料已修改": "✏️", "專員建議": "💬", "系統": "ℹ️"}
    for r in n.head(30).itertuples():
        new = "🆕 " if r.is_read == 0 else ""
        with st.container(border=True):
            st.markdown(f"{new}{icons.get(r.category, '•')} **{r.title}**　"
                        f"<span style='color:#888'>{r.created_at}</span>", unsafe_allow_html=True)
            st.text(r.body)


def sync_tab():
    st.markdown("⚠️ **目前還沒有和 ASUS VivoWatch、BrainLink 真的串接**（沒有使用裝置的即時 API）。"
                "請把裝置匯出的檔案上傳到這裡。平台**不會自己產生任何假資料**，你看到的每一筆都是你上傳的。")
    with st.container(border=True):
        st.markdown("**① 🧠 上傳腦波資料（主要）**")
        ef = st.file_uploader("BrainLink 腦波：整理好的 Excel (.xlsx)，或腦波儀原始紀錄 (.csv，可一次選好幾天)",
                              type=["xlsx", "csv"], key="sync_eeg",
                              accept_multiple_files=True)
        if ef:
            try:
                eeg_new = eeg_from_upload(ef, "sync")
                if not eeg_new.empty and st.button("保存腦波資料"):
                    msg = db.import_eeg_df(me, eeg_new)
                    (st.warning if "沒有重存" in msg else st.success)(msg)
            except Exception as e:
                st.error(f"腦波檔案讀不懂，請確認是整理好的 Excel，或腦波儀匯出的原始 CSV。（{e}）")
        days = db.eeg_days(me)
        if days:
            with st.expander(f"已存的腦波日期（{len(days)} 天）：已存過的日期不會被新上傳的檔案覆蓋"):
                st.caption("某一天真的要重存（例如當初擦油時間填錯），先在這裡刪掉那天，再重新上傳保存。")
                day = st.selectbox("要刪除的日期", days, key="eeg_del_day")
                sure = st.checkbox(f"我確定要刪除 {day} 的腦波資料（刪了就救不回來）", key="eeg_del_sure")
                if st.button("刪除這一天", disabled=not sure, key="eeg_del_btn"):
                    db.delete_eeg_day(me, day)
                    st.success(f"已刪除 {day} 的腦波資料。")
                    st.rerun()
    with st.container(border=True):
        st.markdown("**② ⌚ 上傳手錶匯出的檔案（選填、輔助）**")
        f = st.file_uploader("ASUS VivoWatch CSV，或 Apple 健康 XML / ZIP", type=["csv", "xml", "zip"])
        if f is not None and st.button("上傳並合併"):
            try:
                st.success(db.import_watch_file(me, f))
            except Exception as e:      # 檔案格式不對時，給白話錯誤訊息
                st.error(f"這個檔案讀不懂，請確認是 ASUS 匯出的血壓 CSV，或 Apple 健康匯出的 XML / ZIP。（{e}）")


# ===========================================================================
# 一般用戶模式
# ===========================================================================
def user_mode():
    st.title(f"👋 {me_info['name']}，你好")
    for n in st.session_state.pop("login_notes", []):
        (st.warning if "沒有" in n else st.success)("📥 " + n)
    pending = db.get_requests(me, "待同意")
    if len(pending):
        st.warning(f"你有 **{len(pending)} 個資料修改請求**等待你同意，請點左邊選單的「🔔 通知與同意」處理。")

    page = side_nav([("eeg", "🧠 腦波分析"), ("sleep", "😴 睡眠"), ("overview", "🏠 我的健康總覽"),
                     ("trend", "📈 數據趨勢"), ("watch", "⌚ 手錶：精油前後"),
                     ("notes", f"🔔 通知與同意（{unread}）"), ("sync", "🔄 裝置同步"),
                     ("raw", "📋 我的原始資料")], key="nav_user")
    raw, clean, eeg = load_person(me)
    simulated_note(raw, me)
    if page == "eeg":
        eeg_view(eeg)
    elif page == "sleep":
        sleep_view.render(db.get_sleep(me), lambda rec: db.add_sleep(me, **rec),
                          lambda day: db.delete_sleep(me, day), key="user_sleep")
    elif page == "overview":
        overview_view(clean, eeg)
    elif page == "trend":
        trend_view(clean, eeg)
    elif page == "watch":
        exps = db.get_experiments(me)
        new = experiment_form("exp_user")
        if new:
            db.add_experiment(me, **new)
            st.rerun()
        with st.expander(f"我的精油實驗紀錄（{len(exps)} 次）"):
            experiments_table(exps)
            if len(exps):
                del_id = st.selectbox("刪除一筆紀錄", exps["id"],
                                      format_func=lambda i: f"{exps.set_index('id').loc[i, 'oil_time']:%Y-%m-%d %H:%M} "
                                                            f"{exps.set_index('id').loc[i, 'oil']}")
                if st.button("刪除這筆"):
                    db.delete_experiment(me, del_id)
                    st.rerun()
        oil_view(raw, clean, eeg, exps)

    elif page == "notes":
        if len(pending):
            st.subheader("✋ 等待你同意的修改請求")
            st.caption("管理員**不能直接改你的資料**。只有你按「同意」，資料才會被修改；改完你會收到通知。")
            for r in pending.itertuples():
                with st.container(border=True):
                    st.markdown(f"**{name_of.get(r.requested_by, r.requested_by)}** 想修改 "
                                f"**{r.record_time}** 的 **{db.FIELD_NAMES[r.field]}**："
                                f"`{r.old_value}` → `{r.new_value}`")
                    st.caption(f"原因：{r.reason}　｜　提出時間：{r.created_at}")
                    b1, b2, _ = st.columns([1, 1, 4])
                    if b1.button("✅ 同意", key=f"ok{r.id}", type="primary"):
                        db.decide_request(r.id, True)
                        st.rerun()
                    if b2.button("❌ 拒絕", key=f"no{r.id}"):
                        db.decide_request(r.id, False)
                        st.rerun()
        show_notifications(me)

    elif page == "sync":
        sync_tab()

    elif page == "raw":
        raw, _, _ = load_person(me)
        st.caption("這是你所有的手錶量測。「來源」說明資料從哪來（ASUS CSV、Apple 健康 XML／ZIP，或模擬資料），"
                   "「匯入時間」是存進平台的時間。來源如果寫「（已修改）」，代表那筆經過你同意後被修改過。")
        st.dataframe(raw[["time", "type_name", "sys", "dia", "hr", "stress", "rmssd", "source", "imported_at"]]
                     .rename(columns={"time": "量測時間", "type_name": "類型", "source": "來源", "imported_at": "匯入時間"})
                     .sort_values("量測時間", ascending=False), hide_index=True, width="stretch")


# ===========================================================================
# 管理員模式
# ===========================================================================
def advice_panel(username, key):
    """管理員檢視某位員工 + 寫建議給他。"""
    st.markdown(f"#### {name_of[username]}（{dept_of[username]}）")
    result = person_dashboard(username)
    if not result:
        return
    raw, clean, eeg, summary = result
    daily = daily_table(clean, eeg)
    bad = [m for m in METRIC_ORDER if summary[m]["grade"] == rules.BAD] or ["bp"]
    show = st.multiselect("要看哪些趨勢圖", METRIC_ORDER, default=bad, key=f"{key}_m",
                          format_func=lambda m: rules.METRICS[m]["label"])
    for m in show:
        st.markdown(f"**{rules.METRICS[m]['label']}**")
        trend_chart(daily, m, height=260, key=f"{key}_trend_{m}")

    # 預先幫管理員擬好一段建議（依「不太樂觀」「一般」的指標），管理員可以自己改
    draft = []
    for m in METRIC_ORDER:
        g = summary[m]["grade"]
        if g in (rules.BAD, rules.OK):
            draft.append(f"【{rules.METRICS[m]['label']}】最近 7 天平均 {summary[m]['value']}（{g}）。建議："
                         + rules.ADVICE[m][g][0])
    with st.form(f"advice_{key}"):
        text = st.text_area("給員工的建議（送出後員工會在通知中看到）",
                            value="\n".join(draft) or "目前各項數據都不錯，請繼續保持！", height=150)
        if st.form_submit_button("💬 送出建議", type="primary"):
            db.send_advice(me, username, text)
            st.success(f"已送給 {name_of[username]}，相關警示已標為已處理。")


def admin_mode():
    st.title("🏢 全公司健康管理")
    emps = users[users["role"] == "user"]
    n_demo = int(emps["username"].map(db.is_demo_user).sum())
    if n_demo:
        st.warning(f"🧪 員工名單裡有 **{n_demo} 位虛構的示範員工**（名字後面標「🧪示範」），"
                   "他們的手錶和腦波數據都是程式模擬的，只用來展示功能。下面的全公司統計也包含他們。")
    summaries = {u: db.user_summary(u) for u in emps["username"]}
    alerts = notes[(notes["category"] == "警示") & (notes["handled"] == 0)]
    pending_all = db.get_requests(status="待同意")

    page = side_nav([("t1", "📊 全公司總覽"), ("t2", f"🚨 健康警示（{len(alerts)}）"), ("t3", "👤 員工個別檢視"),
                     ("t4", "✏️ 資料修改請求"), ("t5", "🌿 精油實驗分析"), ("t6", f"🔔 通知（{unread}）")],
                    key="nav_admin")

    # ---------------- 全公司總覽 ----------------
    if page == "t1":
        grade_rows = []
        for u, s in summaries.items():
            for m in METRIC_ORDER:
                grade_rows.append({"username": u, "指標": rules.METRICS[m]["label"], "等級": s[m]["grade"]})
        g = pd.DataFrame(grade_rows)
        n_bad_people = g[g["等級"] == rules.BAD]["username"].nunique()

        k = st.columns(4)
        k[0].metric("員工人數", len(emps))
        k[1].metric("有指標「不太樂觀」的人", n_bad_people)
        k[2].metric("待處理警示", len(alerts))
        k[3].metric("待員工同意的修改請求", len(pending_all))

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**各指標的等級分布（人數）**")
            fig = go.Figure()
            labels = [rules.METRICS[m]["label"] for m in METRIC_ORDER]
            for grade in [rules.GOOD, rules.OK, rules.BAD]:
                cnt = g[g["等級"] == grade].groupby("指標").size().reindex(labels, fill_value=0)
                fig.add_bar(y=cnt.index, x=cnt.values, name=grade, orientation="h",
                            marker_color=rules.GRADE_COLOR[grade], text=cnt.values, textposition="inside")
            fig.update_layout(barmode="stack", height=320, margin=dict(l=10, r=10, t=30, b=10),
                              plot_bgcolor="rgba(0,0,0,0)", legend=dict(orientation="h", y=1.12, x=0),
                              xaxis_title="人數", yaxis=dict(autorange="reversed"))
            st.plotly_chart(fig, width="stretch")
        with c2:
            st.markdown("**各部門趨勢（每日平均）**")
            pick = st.selectbox("指標", ["sys", "hr", "rmssd"],
                                format_func={"sys": "收縮壓", "hr": "心跳", "rmssd": "RMSSD"}.get)
            frames = []
            for u in emps["username"]:
                _, clean, _ = load_person(u)
                frames.append(clean.assign(部門=dept_of[u], 日期=clean["time"].dt.normalize()))
            dept_daily = pd.concat(frames).groupby(["部門", "日期"])[pick].mean().reset_index()
            fig = go.Figure()
            palette = [BLUE, ORANGE, "#1baf7a", "#8a5cf6", "#d64545"]
            for i, (dname, part) in enumerate(dept_daily.groupby("部門")):
                fig.add_scatter(x=part["日期"], y=part[pick], name=dname, mode="lines+markers",
                                line=dict(color=palette[i % len(palette)], width=2))
            fig.update_layout(height=250, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="rgba(0,0,0,0)",
                              legend=dict(orientation="h", y=1.15, x=0), yaxis=dict(gridcolor="rgba(34,211,238,0.10)"))
            st.plotly_chart(fig, width="stretch")

        st.markdown("**員工健康狀況一覽**（最近 7 天平均）")
        table = []
        for u, s in summaries.items():
            row = {"員工": name_of[u], "部門": dept_of[u]}
            for m in METRIC_ORDER:
                row[rules.METRICS[m]["label"]] = f"{rules.GRADE_EMOJI[s[m]['grade']]} {s[m]['value']}"
            table.append(row)
        st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
        st.caption("🟢 優　🟡 一般　🔴 不太樂觀。等級為一般參考值，非醫療診斷。")

    # ---------------- 健康警示 ----------------
    elif page == "t2":
        st.markdown("當員工某個數據落在「不太樂觀」時，系統會**自動**發出警示到這裡。"
                    "請檢視數據後，親自給予建議（**僅是建議，非醫療諮詢或診斷**）。")
        if alerts.empty:
            st.success("目前沒有待處理的警示 🎉")
        for r in alerts.itertuples():
            with st.container(border=True):
                st.markdown(f"🚨 **{r.title}**　<span style='color:#888'>{r.created_at}</span>",
                            unsafe_allow_html=True)
                st.caption(r.body)
                with st.expander("檢視此員工數據並給予建議"):
                    advice_panel(r.about_user, key=f"a{r.id}")
                if st.button("標記為已處理（不另外給建議）", key=f"h{r.id}"):
                    db.mark_alert_handled(r.id)
                    st.rerun()

    # ---------------- 員工個別檢視 ----------------
    elif page == "t3":
        u = st.selectbox("選擇員工", emps["username"], key="view_emp",
                         format_func=lambda x: f"{name_of[x]}（{dept_of[x]}）")
        advice_panel(u, key="v")

    # ---------------- 資料修改請求 ----------------
    elif page == "t4":
        st.info("🔒 管理員**不能直接修改**員工的數據。你在這裡送出的是「修改請求」，"
                "必須員工本人按「同意」才會真的修改，修改完成後系統會通知員工。")
        u = st.selectbox("要修改哪位員工的資料", emps["username"], key="req_emp",
                         format_func=lambda x: f"{name_of[x]}（{dept_of[x]}）")
        raw = db.get_watch(u).sort_values("time", ascending=False).head(50)
        st.caption("這位員工最近的手錶量測（最新在最上面，只能看、不能直接改）：")
        st.dataframe(raw[["time", "type_name", "sys", "dia", "hr", "stress", "rmssd", "source"]],
                     hide_index=True, width="stretch", height=220)
        times = dict(zip(raw["id"], raw["time"].dt.strftime("%Y-%m-%d %H:%M")))
        with st.form("change_form"):
            rec = st.selectbox("要修改哪一筆（依量測時間）", list(times), format_func=times.get)
            c1, c2 = st.columns(2)
            field = c1.selectbox("要修改哪個欄位", db.WATCH_FIELDS, format_func=db.FIELD_NAMES.get)
            new_value = c2.number_input("改成多少", value=0.0, step=1.0)
            reason = st.text_input("修改原因（員工會看到）", placeholder="例如：這筆量測時手錶沒戴好，數值異常")
            if st.form_submit_button("送出修改請求給員工", type="primary"):
                if not reason.strip():
                    st.error("請填寫修改原因，讓員工知道為什麼要改。")
                else:
                    db.request_change(me, u, int(rec), field, new_value, reason.strip())
                    st.success(f"已送出，等待 {name_of[u]} 同意。")
        st.subheader("所有修改請求紀錄")
        reqs = db.get_requests()
        if reqs.empty:
            st.write("還沒有修改請求。")
        else:
            reqs = reqs.assign(員工=reqs["username"].map(name_of), 欄位=reqs["field"].map(db.FIELD_NAMES))
            st.dataframe(reqs[["created_at", "員工", "record_time", "欄位", "old_value", "new_value",
                               "reason", "status", "decided_at"]]
                         .rename(columns={"created_at": "提出時間", "record_time": "量測時間", "old_value": "原值",
                                          "new_value": "新值", "reason": "原因", "status": "狀態",
                                          "decided_at": "決定時間"}),
                         hide_index=True, width="stretch")

    # ---------------- 精油實驗分析（第二版功能） ----------------
    elif page == "t5":
        st.caption("這是原本第二版的精油前後比較功能。可以選範例原始資料，或某位員工的資料。")
        src = st.selectbox("分析哪一份資料", ["__sample__"] + emps["username"].tolist(),
                           format_func=lambda x: "原始範例資料（sample_data）" if x == "__sample__"
                           else f"{name_of[x]}（{dept_of[x]}）")
        if src == "__sample__":
            raw_w = loaders.load_watch_csv(db.SAMPLE_WATCH)
            eeg = loaders.load_eeg_excel(db.SAMPLE_EEG)
        else:
            raw_w, eeg = db.get_watch(src), db.get_eeg(src)
        experiment_view.render(raw_w, eeg, None if src == "__sample__" else db.get_experiments(src))

    elif page == "t6":
        show_notifications(me)


if is_admin:
    admin_mode()
else:
    user_mode()
footer_note(FOOTER)
