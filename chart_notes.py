"""
chart_notes.py：圖表下面的「📖 怎麼看這張圖」解說。

每張圖的解說分兩段：
1. 怎麼看：固定的說明（顏色、線、格子代表什麼）
2. 這次的數據：程式依照「你現在的資料」自動算出重點（哪個變最多、變多還是變少、要注意什麼）
   → 換一批資料，解說也會跟著變，不是寫死的文字。
"""
import pandas as pd
import streamlit as st

BAND_GROUPS = {   # 把 8 個頻段合成 5 組，比較好講
    "δ Delta（深睡）": ["Delta"],
    "θ Theta（想睡、放空）": ["Theta"],
    "α Alpha（放鬆）": ["Low Alpha", "High Alpha"],
    "β Beta（清醒、緊張）": ["Low Beta", "High Beta"],
    "γ Gamma（高度專注）": ["Low Gamma", "High Gamma"],
}
NAMES = {"Attention": "專注度 Attention", "Meditation": "放鬆度 Meditation", "Pressure": "壓力 Pressure"}


def box(how: list, findings: list, caution: list = None):
    """畫出一個有框的解說區塊。how / findings / caution 都是一句一句的清單。"""
    with st.container(border=True):
        st.markdown("**📖 怎麼看這張圖**\n" + "\n".join(f"- {t}" for t in how))
        if findings:
            st.markdown("**🔎 這次的數據告訴我們**\n" + "\n".join(f"- {t}" for t in findings))
        if caution:
            st.markdown("**⚠️ 解讀時要小心**\n" + "\n".join(f"- {t}" for t in caution))


def _pct_change(eeg: pd.DataFrame, metrics) -> pd.DataFrame:
    """每個時段比擦前變多少 %（跟熱圖用一樣的算法）。列 = 時段（不含擦前），欄 = 指標。"""
    avg = eeg.groupby("stage", observed=True)[metrics].mean()
    if "pre" not in avg.index or len(avg) < 2:
        return pd.DataFrame()
    return (avg.drop(index="pre") - avg.loc["pre"]) / avg.loc["pre"].abs() * 100


def _word(v: float) -> str:
    if abs(v) < 5:
        return f"差不多（{v:+.0f}%）"
    return f"{'增加' if v > 0 else '減少'} {abs(v):.0f}%"


def heatmap_note(eeg: pd.DataFrame, metrics, stage_label):
    pct = _pct_change(eeg, metrics)
    how = [
        "每一**列**是一個指標，每一**欄**是擦油後的一段時間（每 5 分鐘一段）。",
        "格子裡的數字 = 那段時間的平均，**比擦前（戴上後前 5 分鐘）多或少幾 %**。",
        "🟦 藍色 = 比擦前多，🟥 紅色 = 比擦前少，灰色 = 差不多。顏色越深，變得越多。",
        "看法：先**橫著看一列**（這個指標擦油後一路怎麼變），再**直著看一欄**（同一段時間哪些指標一起變）。",
    ]
    findings, caution = [], []
    if pct.empty:
        box(how, findings)
        return
    overall = pct.mean()                      # 每個指標：所有擦後時段的平均變化
    for m in ("Meditation", "Attention"):
        if m in overall:
            findings.append(f"**{NAMES[m]}**：擦後整體平均比擦前{_word(overall[m])}。"
                            + ("（放鬆度變低 = 腦波儀判斷比較不放鬆）" if m == "Meditation" and overall[m] <= -5 else ""))
    groups = {g: [c for c in cols if c in overall] for g, cols in BAND_GROUPS.items()}
    parts = [f"{g.split('（')[0]} {_word(overall[cols].mean())}" for g, cols in groups.items() if cols]
    if parts:
        findings.append("各種腦波（擦後平均）：" + "、".join(parts) + "。")
    a = [c for c in groups.get("α Alpha（放鬆）", [])]
    b = [c for c in groups.get("β Beta（清醒、緊張）", [])]
    if a and b:
        da, db_ = overall[a].mean(), overall[b].mean()
        if da > 5 and db_ < -5:
            findings.append("α（放鬆）變多、β（緊張）變少：這是**比較放鬆**的典型樣子。")
        elif da < -5 and db_ > 5:
            findings.append("α（放鬆）變少、β（緊張）變多：這比較像**變清醒、變緊繃**。")
        else:
            findings.append("α（放鬆）和 β（緊張）沒有出現「一個變多、一個變少」的清楚放鬆樣子。")
    s = pct.stack()
    (hi_stage, hi_m), (lo_stage, lo_m) = s.idxmax(), s.idxmin()
    findings.append(f"增加最多的一格：**{hi_m}** 在「{stage_label(hi_stage)}」{s.max():+.0f}%；"
                    f"減少最多的一格：**{lo_m}** 在「{stage_label(lo_stage)}」{s.min():+.0f}%。")
    if "Pressure" in pct and "Meditation" in pct:
        caution.append("**Pressure 不是另外量的**，它就是 100 − 放鬆度，所以一定跟放鬆度反方向，看放鬆度那一列就好。")
    if "Delta" in pct and pct["Delta"].abs().max() > 50:
        caution.append("**Delta 跳很大**（超過 ±50%）。Delta 很容易被眨眼、動頭、剛戴上時沒戴穩干擾，"
                       "擦前那段剛戴上、或剛擦完油還在動，都可能讓 Delta 忽高忽低，不一定是真的腦波變化。")
    if any(c in pct for c in ("Low Gamma", "High Gamma")):
        caution.append("Gamma 也容易混進肌肉雜訊（咬牙、皺眉），單看 Gamma 變多不代表更專注。")
    n = eeg["date"].nunique()
    caution.append(f"這是 **{n} 天平均**後的結果。天數少時，一天特別高或低就會把整格顏色拉走；"
                   "顏色深**不代表統計上有意義**，要看上面放鬆度的 p 值。")
    box(how, findings, caution)


def composition_note(eeg: pd.DataFrame):
    how = [
        "每一根長條是一段時間，裡面分成 5 塊，代表 5 種腦波各占**全部腦波的幾 %**（加起來 100%）。",
        "由下到上（顏色由深到淺）是由慢到快的腦波：δ 深睡 → θ 想睡 → α 放鬆 → β 緊張 → γ 高度專注。",
        "比較第一根「擦前」和後面幾根「擦後」：哪一塊變厚、哪一塊變薄。",
    ]
    cols = {g: [c for c in cs if c in eeg] for g, cs in BAND_GROUPS.items()}
    cols = {g: c for g, c in cols.items() if c}
    findings = []
    avg = eeg.groupby("stage", observed=True)[[c for cs in cols.values() for c in cs]].mean()
    if "pre" in avg.index and len(avg) > 1:
        tot = pd.DataFrame({g: avg[c].sum(axis=1) for g, c in cols.items()})
        share = tot.div(tot.sum(axis=1), axis=0) * 100
        pre, post = share.loc["pre"], share.drop(index="pre").mean()
        diff = (post - pre).sort_values()
        findings.append(f"擦前占最多的是 **{pre.idxmax().split('（')[0]}**（{pre.max():.0f}%），"
                        f"擦後平均占最多的是 **{post.idxmax().split('（')[0]}**（{post.max():.0f}%）。")
        findings.append(f"擦後**變厚最多**：{diff.index[-1].split('（')[0]}（{pre[diff.index[-1]]:.0f}% → {post[diff.index[-1]]:.0f}%）；"
                        f"**變薄最多**：{diff.index[0].split('（')[0]}（{pre[diff.index[0]]:.0f}% → {post[diff.index[0]]:.0f}%）。")
    caution = ["Delta 通常本來就占最大塊，而且容易受動作干擾；它一變，其他幾塊的 % 會被「擠」著一起變。"]
    box(how, findings, caution)


def pre_post_note(eeg: pd.DataFrame, metric: str):
    how = [
        "每一條線是一天：左邊的點是擦前，右邊的點是擦後（擦後 5～30 分鐘的平均）。",
        "線往上 = 那天擦後變高，線往下 = 那天擦後變低。",
        "白色虛線是所有天的平均。如果大部分的線都往同一個方向，結果比較可信。",
    ]
    w = eeg.pivot_table(index="date", columns="stage", values=metric, observed=True)
    findings = []
    if "pre" in w and w.shape[1] > 1:
        post = w.drop(columns="pre").mean(axis=1)
        up, down = int((post > w["pre"]).sum()), int((post < w["pre"]).sum())
        findings.append(f"{len(w)} 天裡，**{up} 天往上、{down} 天往下**。"
                        + ("方向很一致。" if min(up, down) == 0 and len(w) >= 3 else
                           "方向不一致，代表每天的狀況差很多。" if min(up, down) > 0 else ""))
    box(how, findings)


def stage_line_note(eeg: pd.DataFrame, metric: str, stage_label):
    how = [
        "橫軸是時間：擦前 → 擦後每 5 分鐘一段（擦油那 5 分鐘不算，所以沒有）。",
        "每一條細線是一天，白色粗虛線是所有天的平均。看粗虛線怎麼走就知道整體趨勢。",
    ]
    avg = eeg.groupby("stage", observed=True)[metric].mean()
    findings = []
    if "pre" in avg.index and len(avg) > 1:
        post = avg.drop(index="pre")
        findings.append(f"{metric} 平均：擦前 **{avg['pre']:.1f}**；擦後最高在「{stage_label(post.idxmax())}」"
                        f"（{post.max():.1f}），最低在「{stage_label(post.idxmin())}」（{post.min():.1f}）。")
        first, last = post.iloc[0], post.iloc[-1]
        trend = "越來越高" if last - first > 3 else "越來越低" if first - last > 3 else "大致持平"
        findings.append(f"從擦後第一段到最後一段：{first:.1f} → {last:.1f}，{trend}。")
    box(how, findings)
