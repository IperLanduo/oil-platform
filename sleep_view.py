"""
sleep_view.py：😴 睡眠分頁。

資料從哪來？ASUS 手錶 App 的「睡眠」頁（每日）。App 沒有匯出睡眠檔案的功能，
所以讓使用者每天早上照 App 上的數字填一次表單。

要回答的問題：「有用精油的晚上」是不是比「沒用精油的晚上」睡得比較好？
這是兩群「不同的晚上」在比，所以用「獨立樣本」的比較（Welch t 檢定），
跟腦波那種「同一天擦前 vs 擦後」的「配對」比較不一樣。
"""
import datetime as dt

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from scipy import stats

import viz

# 要比較的指標：(欄位, 顯示名稱, 單位, 數字變高是不是比較好)
SLEEP_METRICS = [
    ("score", "睡眠分數", "分", True),
    ("asleep_min", "睡眠時間", "分鐘", True),
    ("deep_min", "深眠", "分鐘", True),
    ("rem_min", "REM（作夢期）", "分鐘", True),
    ("light_min", "淺眠", "分鐘", None),
    ("awake_min", "清醒（躺在床上但醒著）", "分鐘", False),
    ("deep_pct", "深眠比例", "%", True),
    ("rem_pct", "REM 比例", "%", True),
    ("awake_pct", "清醒比例", "%", False),
    ("hr", "平均心率", "次/分", False),
    ("spo2", "平均血氧", "%", True),
    ("turns", "翻身次數", "次", False),
]


def hm(minutes) -> str:
    """把 87 分鐘寫成「1h 27m」，跟手錶 App 一樣好讀。"""
    if minutes is None or pd.isna(minutes):
        return "—"
    m = int(round(minutes))
    return f"{m // 60}h {m % 60:02d}m"


NUMERIC_FIELDS = ("used_oil", "score", "in_bed_min", "asleep_min", "awake_min", "rem_min",
                  "light_min", "deep_min", "spo2", "hr", "turns")


def as_numbers(df: pd.DataFrame) -> pd.DataFrame:
    """
    訪客模式的資料是一筆一筆 dict 拼起來的，空白格子是 None，pandas 會把整欄當成「物件」型態。
    這種欄位 t 檢定算不了，丟給 plotly 畫圖也會變成一串文字、長條畫不出來。
    所以一進睡眠分頁就先把這些欄位全部轉成數字（空白變 NaN）。
    """
    df = df.copy()
    for c in NUMERIC_FIELDS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
    return df


def add_derived(df: pd.DataFrame) -> pd.DataFrame:
    """多算一個「深眠比例」= 深眠 ÷ 在床總時間（App 上的 % 也是這樣算的）。"""
    df = as_numbers(df)
    if len(df):
        for c in ("deep", "rem", "awake"):
            df[f"{c}_pct"] = df[f"{c}_min"] / df["in_bed_min"] * 100
    else:
        for c in ("deep", "rem", "awake"):
            df[f"{c}_pct"] = pd.Series(dtype=float)
    return df


def compare_groups(df: pd.DataFrame) -> pd.DataFrame:
    """
    每個指標：有用精油的晚上平均、沒用精油的晚上平均、差多少、p 值。
    p 值用 Welch t 檢定（兩群人數或變異不一樣時也能用）；任一群少於 2 晚就不算 p 值。
    """
    df = add_derived(df)
    oil = df[df["used_oil"] == 1]
    no = df[df["used_oil"] == 0]
    rows = []
    for col, name, unit, _ in SLEEP_METRICS:
        a, b = oil[col].dropna(), no[col].dropna()
        p = None
        if len(a) >= 2 and len(b) >= 2 and (a.std() > 0 or b.std() > 0):
            p = stats.ttest_ind(a, b, equal_var=False).pvalue
        rows.append({"指標": name, "單位": unit, "用精油 平均": a.mean() if len(a) else None,
                     "沒用精油 平均": b.mean() if len(b) else None,
                     "差（用 − 沒用）": (a.mean() - b.mean()) if len(a) and len(b) else None,
                     "用精油 晚數": len(a), "沒用精油 晚數": len(b), "p 值": p})
    return pd.DataFrame(rows)


def _v(key, default):
    """格子已經被「讀取截圖」填過值，就不要再給預設值（兩個都給，Streamlit 會跳警告）。"""
    return {} if key in st.session_state else {"value": default}


def _hm_input(col, label, key, default=0):
    """「幾小時幾分」兩個小格子，回傳總分鐘數。"""
    c1, c2 = col.columns(2)
    h = c1.number_input(f"{label}：小時", 0, 24, key=f"{key}_h", **_v(f"{key}_h", default // 60))
    m = c2.number_input("分", 0, 59, key=f"{key}_m", **_v(f"{key}_m", default % 60))
    return h * 60 + m


def sleep_form(key: str):
    """照手錶 App「睡眠 → 每日」那一頁填。回傳 dict，沒按儲存就回傳 None。"""
    with st.form(key, clear_on_submit=True):
        st.markdown("**📝 記錄一晚的睡眠**（打開手錶 App →「睡眠」→「每日」，照上面的數字填）")
        c1, c2 = st.columns(2)
        d = c1.date_input("日期（App 上顯示的日期，也就是起床那天）", key=f"{key}_date",
                          **_v(f"{key}_date", "today"))
        used = c2.radio("這晚睡前有沒有用精油？（截圖裡沒有，一定要自己選）", ["有", "沒有"], horizontal=True,
                        index=None, key=f"{key}_used")
        oil = c2.text_input("用了什麼精油、怎麼用（例如：薰衣草 2 滴、擴香）", key=f"{key}_oil")
        score = c1.number_input("睡眠分數（/100）", 0, 100, key=f"{key}_score", **_v(f"{key}_score", 0))
        asleep = _hm_input(c1, "睡眠時間", f"{key}_asleep")
        in_bed = _hm_input(c2, "總時（在床上的總時間）", f"{key}_inbed")
        st.caption("下面四個是「詳細資料」裡的時間（不用填 %，平台會自己算）")
        r1a, r1b = st.columns(2)       # 一列一列排，按 Tab 鍵的順序才會跟 App 一樣：清醒 → REM → 淺眠 → 深眠
        awake = _hm_input(r1a, "清醒", f"{key}_awake")
        rem = _hm_input(r1b, "REM", f"{key}_rem")
        r2a, r2b = st.columns(2)
        light = _hm_input(r2a, "淺眠", f"{key}_light")
        deep = _hm_input(r2b, "深眠", f"{key}_deep")
        c5, c6, c7 = st.columns(3)
        spo2 = c5.number_input("平均血氧參考值", 0, 100, key=f"{key}_spo2", **_v(f"{key}_spo2", 0))
        hr = c6.number_input("平均心率", 0, 200, key=f"{key}_hr", **_v(f"{key}_hr", 0))
        turns = c7.number_input("翻身次數", 0, 200, key=f"{key}_turns", **_v(f"{key}_turns", 0))
        notes = st.text_input("備註（例如：喝了咖啡、很晚睡、有運動）", key=f"{key}_notes")
        if st.form_submit_button("儲存這一晚", type="primary"):
            if used is None:
                st.error("請選「這晚睡前有沒有用精油」，這是比較的關鍵。")
                return None
            if in_bed == 0 or score == 0:
                st.error("至少要填「睡眠分數」和「總時」，不然沒辦法比較。")
                return None
            if awake + rem + light + deep > in_bed + 5:
                st.warning("清醒＋REM＋淺眠＋深眠，比「總時」還多，請檢查有沒有填錯（還是先幫你存起來了）。")
            zero_none = lambda v: None if v == 0 else v   # 沒填（0）就當作沒有資料，不要拉低平均
            return {"date": pd.Timestamp(d), "used_oil": 1 if used == "有" else 0, "oil": oil.strip(),
                    "score": score, "in_bed_min": in_bed, "asleep_min": zero_none(asleep),
                    "awake_min": awake, "rem_min": rem, "light_min": light, "deep_min": deep,
                    "spo2": zero_none(spo2), "hr": zero_none(hr), "turns": turns, "notes": notes.strip()}
    return None


DUR_COLS = [("asleep_min", "睡眠時間"), ("in_bed_min", "總時"), ("awake_min", "清醒"), ("rem_min", "REM"),
            ("light_min", "淺眠"), ("deep_min", "深眠")]
NUM_COLS = [("score", "睡眠分數"), ("spo2", "平均血氧"), ("hr", "平均心率"), ("turns", "翻身次數")]


def table_to_records(table: pd.DataFrame) -> list:
    """把「截圖讀出來、你檢查過的表格」變回一晚一筆、可以存進資料庫的格式。"""
    import sleep_ocr
    recs = []
    for r in table.to_dict("records"):
        rec = {"date": pd.Timestamp(r["日期"]), "used_oil": 1 if r["有用精油？"] == "有" else 0,
               "oil": str(r["精油種類"] or "").strip(), "notes": str(r["備註"] or "").strip()}
        for c, name in NUM_COLS:
            rec[c] = None if pd.isna(r[name]) else float(r[name])
        for c, name in DUR_COLS:
            rec[c] = sleep_ocr.parse_duration(str(r[name] or ""))
        recs.append(rec)
    return recs


def screenshot_import(save, key: str):
    """
    以截圖為主的流程：
    1. 上傳一晚或好幾晚的睡眠截圖 → 2. 平台辨識，一晚一列放進表格
    3. 你對照截圖、選「有沒有用精油」→ 4. 一次儲存
    """
    with st.container(border=True):
        st.markdown("**📸 上傳睡眠截圖（主要方式）**")
        st.caption("手錶 App →「睡眠」→「每日」，往下滑把整頁截下來（通常兩張）。好幾晚的截圖可以一次全部選，"
                   "平台會看截圖上的日期自動分開。中文、英文介面、深色淺色模式都可以。辨識在你自己的電腦上進行，截圖不會傳到網路上。")
        shots = st.file_uploader("睡眠截圖（.png / .jpg，可一次選很多張）", type=["png", "jpg", "jpeg"],
                                 accept_multiple_files=True, key=f"{key}_shots")
        if shots and st.button("🔍 讀取截圖", key=f"{key}_read", type="primary"):
            try:
                import sleep_ocr
                with st.spinner("辨識中…第一次會比較久（要載入辨識模型）"):
                    nights, no_date = sleep_ocr.read_by_night(shots)
                rows = []
                for day in sorted(nights):
                    f = nights[day]
                    row = {"日期": day, "有用精油？": None, "精油種類": "", "檢查": ""}
                    for c, name in NUM_COLS:
                        row[name] = f.get(c)
                    for c, name in DUR_COLS:
                        row[name] = hm(f.get(c)).replace("—", "")
                    parts = [f.get(c) for c in ("awake_min", "rem_min", "light_min", "deep_min")]
                    ok = None not in parts and f.get("in_bed_min") and abs(sum(parts) - f["in_bed_min"]) <= 5
                    row["檢查"] = "✅ 加總正確" if ok else "⚠️ 有數字沒讀到或對不上，請對照截圖"
                    row["備註"] = ""
                    rows.append(row)
                st.session_state[f"{key}_nights"] = pd.DataFrame(rows)
                st.session_state[f"{key}_nodate"] = no_date
            except ImportError:
                st.error("還沒安裝文字辨識套件。請在終端機輸入：pip install rapidocr_onnxruntime ，裝好後重新啟動平台。")

        table = st.session_state.get(f"{key}_nights")
        if st.session_state.get(f"{key}_nodate"):
            st.warning("這些截圖找不到日期，沒有用到：" + "、".join(st.session_state[f"{key}_nodate"])
                       + "（請截到有日期的那一段）")
        if table is None:
            return
        if table.empty:
            st.warning("沒有讀到任何一晚的資料。")
            return
        st.success(f"讀到 **{len(table)} 晚**。請對照截圖檢查，並在「有用精油？」那一欄每晚都選好，再按儲存。"
                   "格子可以直接點兩下修改；時間的寫法跟 App 一樣，例如 5h27m。")
        edited = st.data_editor(
            table, hide_index=True, width="stretch", key=f"{key}_editor",
            column_config={
                "日期": st.column_config.TextColumn(disabled=True),
                "有用精油？": st.column_config.SelectboxColumn(options=["有", "沒有"], required=True),
                "檢查": st.column_config.TextColumn(disabled=True),
            })
        if st.button("💾 儲存這幾晚", key=f"{key}_save", type="primary"):
            if edited["有用精油？"].isna().any():
                st.error("還有晚上沒選「有用精油？」。這是比較的關鍵，每一晚都要選。")
                return
            recs = table_to_records(edited)
            skipped = [pd.Timestamp(r["date"]).strftime("%Y-%m-%d") for r in recs if save(r) is False]
            st.session_state.pop(f"{key}_nights", None)
            st.session_state.pop(f"{key}_nodate", None)
            st.session_state[f"{key}_skipped"] = skipped
            st.toast(f"已儲存 {len(recs) - len(skipped)} 晚")
            st.rerun()


def sleep_table(df: pd.DataFrame):
    if df.empty:
        st.caption("還沒有任何睡眠紀錄。")
        return
    d = add_derived(df).sort_values("date", ascending=False)
    show = pd.DataFrame({
        "日期": d["date"].dt.strftime("%Y-%m-%d"),
        "精油": d.apply(lambda r: ("✅ " + (r["oil"] or "有")) if r["used_oil"] == 1 else "—", axis=1),
        "分數": d["score"], "睡眠時間": d["asleep_min"].map(hm), "總時": d["in_bed_min"].map(hm),
        "清醒": d["awake_min"].map(hm), "REM": d["rem_min"].map(hm), "淺眠": d["light_min"].map(hm),
        "深眠": d["deep_min"].map(hm), "深眠%": d["deep_pct"].round(0),
        "血氧": d["spo2"], "心率": d["hr"], "翻身": d["turns"], "備註": d["notes"],
    })
    st.dataframe(show, hide_index=True, width="stretch")


def sleep_compare(df: pd.DataFrame):
    """有用精油 vs 沒用精油的晚上。"""
    st.markdown("#### 🌙 有用精油的晚上 vs 沒用精油的晚上")
    n_oil, n_no = int((df["used_oil"] == 1).sum()), int((df["used_oil"] == 0).sum())
    st.caption(f"目前：有用精油 **{n_oil} 晚**、沒用精油 **{n_no} 晚**。")
    if n_oil == 0 or n_no == 0:
        st.info("要比較，**兩種晚上都要有紀錄**。沒用精油的晚上就是「對照組」：同樣的生活作息、只差沒用精油，"
                "這樣才能看出差別是不是來自精油。建議兩種晚上各記錄至少 7 晚，而且交錯安排（不要前一週全用、後一週全不用）。")
    else:
        table = compare_groups(df)
        fmt = table.copy()
        for c in ["用精油 平均", "沒用精油 平均", "差（用 − 沒用）"]:
            fmt[c] = fmt[c].map(lambda v: "—" if v is None or pd.isna(v) else f"{v:.1f}")
        fmt["p 值"] = fmt["p 值"].map(lambda v: "資料太少" if v is None or pd.isna(v) else f"{v:.3f}")
        bars = table[table["指標"].isin(["睡眠分數", "深眠比例", "REM 比例", "清醒比例"])]
        st.plotly_chart(viz.sleep_compare_bars(bars), width="stretch")
        st.caption("同一組裡藍色（有用精油）比灰色高，代表有用精油的晚上那一項比較高。"
                   "清醒比例是「越低越好」，其他三個是越高越好。")
        st.dataframe(fmt, hide_index=True, width="stretch")
        st.caption("p 值：如果精油其實沒效果，光靠運氣也會看到這麼大差異的機率。小於 0.05 才比較不像巧合；"
                   "兩種晚上各至少要 2 晚才能算。就算 p 很小，也不能證明是精油造成的（可能那幾天剛好比較累）。")

    # 每晚睡眠分數的長條圖：有用精油 = 藍色、沒用 = 灰色
    d = df.sort_values("date")
    fig = go.Figure()
    for flag, name, color in [(1, "有用精油", viz.BLUE), (0, "沒用精油", viz.GRAY)]:
        g = d[d["used_oil"] == flag]
        fig.add_bar(x=g["date"], y=g["score"], name=name, marker_color=color)
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10),
                      yaxis=dict(title="睡眠分數", range=[0, 100]), legend=dict(orientation="h", y=1.15, x=0),
                      bargap=0.35)
    fig.update_xaxes(tickformat="%m/%d")                     # 日期寫成 12/03
    if len(d) and (d["date"].max() - d["date"].min()).days <= 14:
        fig.update_xaxes(dtick=86400000)                     # 兩週以內：一天一格
    st.plotly_chart(viz.dark(fig), width="stretch")
    st.caption("每一根是一晚的睡眠分數：藍色 = 有用精油、灰色 = 沒用精油。")


def render(df: pd.DataFrame, save, delete=None, key="sleep"):
    """
    整個睡眠分頁。
    df：目前的睡眠紀錄；save(dict)：存一晚；delete(date)：刪一晚（訪客可以不給）。
    """
    df = as_numbers(df)     # 先把欄位轉成數字，後面的表格、圖、統計才不會出錯
    st.markdown("### 😴 睡眠：精油有沒有幫助入睡？")
    st.caption("資料來源：ASUS 手錶 App 的睡眠頁截圖。上傳截圖 → 平台自動讀出數字 → 你確認後儲存。")
    skipped = st.session_state.pop(f"{key}_skipped", None)
    if skipped:
        st.warning("這幾晚之前已經存過，為了不覆蓋原本的數據，**沒有重存**：" + "、".join(skipped)
                   + "。如果真的要改，請先在下面「所有睡眠紀錄」刪掉那一晚，再重新存。")
    screenshot_import(save, key)
    with st.expander("沒有截圖？手動填一晚"):
        new = sleep_form(f"{key}_form")
    if new:
        st.session_state[f"{key}_skipped"] = [] if save(new) is not False else [
            pd.Timestamp(new["date"]).strftime("%Y-%m-%d")]
        st.rerun()
    with st.expander(f"所有睡眠紀錄（{len(df)} 晚）", expanded=True):
        sleep_table(df)
        if delete is not None and len(df):
            day = st.selectbox("刪除一晚（填錯時用）", df["date"].dt.strftime("%Y-%m-%d"), key=f"{key}_del")
            if st.button("刪除這一晚", key=f"{key}_delbtn"):
                delete(day)
                st.rerun()
    if len(df):
        st.markdown("#### 🛏️ 每晚的睡眠階段")
        st.plotly_chart(viz.sleep_stages(df), width="stretch")
        st.caption("每一條是一晚，🌿 = 那晚有用精油。藍 = 深眠、綠 = 淺眠、紫 = REM、橘 = 清醒，滑鼠移上去看幾小時幾分。")
        sleep_compare(df)
